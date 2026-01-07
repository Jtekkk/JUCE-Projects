/*
  ==============================================================================

    This file contains the basic framework code for a JUCE plugin processor.

  ==============================================================================
*/

#include "PluginProcessor.h"
#include "PluginEditor.h"
#include <array>

namespace
{
constexpr float kBandPassOffsetHz = 10.0f;
constexpr float kBandPassQLeft = 2.7f;
constexpr float kBandPassQRight = 2.73f;
constexpr float kMinimumBandPassHz = 20.0f;
constexpr double kParameterSmoothingSeconds = 0.02;
constexpr double kOutputSmoothingSeconds = 0.02;
} // namespace

//==============================================================================
GramophonyAudioProcessor::GramophonyAudioProcessor()
#ifndef JucePlugin_PreferredChannelConfigurations
    : AudioProcessor (BusesProperties()
#if ! JucePlugin_IsMidiEffect
#if ! JucePlugin_IsSynth
                          .withInput ("Input", juce::AudioChannelSet::stereo(), true)
#endif
                          .withOutput ("Output", juce::AudioChannelSet::stereo(), true)
#endif
                          ),
      apvts (*this, nullptr, "Parameters", createParameters())
#endif
{
}

GramophonyAudioProcessor::~GramophonyAudioProcessor()
{
}

//==============================================================================
const juce::String GramophonyAudioProcessor::getName() const
{
    return JucePlugin_Name;
}

bool GramophonyAudioProcessor::acceptsMidi() const
{
#if JucePlugin_WantsMidiInput
    return true;
#else
    return false;
#endif
}

bool GramophonyAudioProcessor::producesMidi() const
{
#if JucePlugin_ProducesMidiOutput
    return true;
#else
    return false;
#endif
}

bool GramophonyAudioProcessor::isMidiEffect() const
{
#if JucePlugin_IsMidiEffect
    return true;
#else
    return false;
#endif
}

double GramophonyAudioProcessor::getTailLengthSeconds() const
{
    return 0.0;
}

int GramophonyAudioProcessor::getNumPrograms()
{
    return 1; // NB: some hosts don't cope very well if you tell them there are 0 programs,
        // so this should be at least 1, even if you're not really implementing programs.
}

int GramophonyAudioProcessor::getCurrentProgram()
{
    return 0;
}

void GramophonyAudioProcessor::setCurrentProgram (int /*index*/)
{
}

const juce::String GramophonyAudioProcessor::getProgramName (int /*index*/)
{
    return {};
}

void GramophonyAudioProcessor::changeProgramName (int /*index*/, const juce::String& /*newName*/)
{
}

//==============================================================================
void GramophonyAudioProcessor::prepareToPlay (double sampleRate, int samplesPerBlock)
{
    // Use this method as the place to do any pre-playback
    // initialisation that you need..
    juce::dsp::ProcessSpec spec = { sampleRate,
                                    static_cast<juce::uint32> (samplesPerBlock),
                                    static_cast<juce::uint32> (getMainBusNumOutputChannels()) };

    chorus_.prepare (spec);

    mix_.prepare (spec);

    filter_ch1_.prepare (spec);
    filter_ch2_.prepare (spec);
    resetSmoothers (sampleRate);
    updateFilters (toneCentreHz_.getCurrentValue());
}

void GramophonyAudioProcessor::releaseResources()
{
    // When playback stops, you can use this as an opportunity to free up any
    // spare memory, etc.
}

#ifndef JucePlugin_PreferredChannelConfigurations
bool GramophonyAudioProcessor::isBusesLayoutSupported (const BusesLayout& layouts) const
{
#if JucePlugin_IsMidiEffect
    juce::ignoreUnused (layouts);
    return true;
#else
    // This is the place where you check if the layout is supported.
    // In this template code we only support mono or stereo.
    if (layouts.getMainOutputChannelSet() != juce::AudioChannelSet::mono()
        && layouts.getMainOutputChannelSet() != juce::AudioChannelSet::stereo())
        return false;

        // This checks if the input layout matches the output layout
#if ! JucePlugin_IsSynth
    if (layouts.getMainOutputChannelSet() != layouts.getMainInputChannelSet())
        return false;
#endif

    return true;
#endif
}
#endif

void GramophonyAudioProcessor::processBlock (juce::AudioBuffer<float>& buffer, juce::MidiBuffer& /*midiMessages*/)
{
    juce::ScopedNoDenormals noDenormals;
    const auto totalNumInputChannels = getTotalNumInputChannels();
    const auto totalNumOutputChannels = getTotalNumOutputChannels();
    const auto numSamples = buffer.getNumSamples();

    for (auto channel = totalNumInputChannels; channel < totalNumOutputChannels; ++channel)
    {
        buffer.clear (channel, 0, numSamples);
    }

    if (numSamples == 0)
        return;

    mix_.pushDrySamples (buffer);

    const auto* thresholdParam = apvts.getRawParameterValue (Parameters::compress);
    const auto* toneParam = apvts.getRawParameterValue (Parameters::tone);
    const auto* vibratoParam = apvts.getRawParameterValue (Parameters::vibrato);
    const auto* vibratoRateParam = apvts.getRawParameterValue (Parameters::vibratoRate);
    const auto* mixParam = apvts.getRawParameterValue (Parameters::mix);
    const auto* outputGainParam = apvts.getRawParameterValue (Parameters::outputGain);

    jassert (thresholdParam != nullptr && toneParam != nullptr && vibratoParam != nullptr && vibratoRateParam != nullptr
             && mixParam != nullptr && outputGainParam != nullptr);

    compressorThreshold_.setTargetValue (thresholdParam->load());
    toneCentreHz_.setTargetValue (toneParam->load());
    vibratoDepth_.setTargetValue (vibratoParam->load());
    vibratoRate_.setTargetValue (vibratoRateParam->load());
    mixControl_.setTargetValue (mixParam->load());
    outputGainLinear_.setTargetValue (juce::Decibels::decibelsToGain (outputGainParam->load()));

    const auto toneForBlock = toneCentreHz_.getNextValue();
    if (! juce::approximatelyEqual (toneForBlock, lastToneHz_))
    {
        updateFilters (toneForBlock);
        lastToneHz_ = toneForBlock;
    }

    toneCentreHz_.skip (numSamples - 1);

    const auto vibratoDepth = vibratoDepth_.getNextValue();
    vibratoDepth_.skip (numSamples - 1);
    const auto vibratoRate = vibratoRate_.getNextValue();
    vibratoRate_.skip (numSamples - 1);
    const auto mixValue = mixControl_.getNextValue();
    mixControl_.skip (numSamples - 1);

    std::array<float*, 2> channelData { nullptr, nullptr };
    for (int channel = 0; channel < totalNumInputChannels; ++channel)
    {
        channelData[static_cast<size_t> (channel)] = buffer.getWritePointer (channel);
    }

    for (int sample = 0; sample < numSamples; ++sample)
    {
        const auto threshold = compressorThreshold_.getNextValue();
        const auto makeupGain = 5.0f - (11.0f * threshold * threshold);

        for (int channel = 0; channel < totalNumInputChannels; ++channel)
        {
            auto* channelPointer = channelData[static_cast<size_t> (channel)];
            jassert (channelPointer != nullptr);
            auto processedSample = channelPointer[sample];

            if (processedSample >= threshold)
            {
                processedSample = (processedSample / 4.0f) + (3.0f * threshold / 4.0f);
            }
            else if (processedSample <= -threshold)
            {
                processedSample = (processedSample / 4.0f) - (3.0f * threshold / 4.0f);
            }

            processedSample *= makeupGain;

            if (channel == 0)
            {
                processedSample = filter_ch1_.processSample (processedSample);
            }
            else if (channel == 1)
            {
                processedSample = filter_ch2_.processSample (processedSample);
            }

            channelPointer[sample] = processedSample;
        }
    }

    auto block = juce::dsp::AudioBlock<float> (buffer);
    auto contextToUse = juce::dsp::ProcessContextReplacing<float> (block);

    chorus_.setRate (vibratoRate);
    chorus_.setDepth (vibratoDepth);
    chorus_.setCentreDelay (1.0f);
    chorus_.setFeedback (0.0f);
    chorus_.setMix (1.0f);

    chorus_.process (contextToUse);

    mix_.setWetMixProportion (1.0f - mixValue);
    mix_.mixWetSamples (block);

    const auto startGain = outputGainLinear_.getCurrentValue();
    outputGainLinear_.skip (numSamples);
    const auto endGain = outputGainLinear_.getCurrentValue();
    buffer.applyGainRamp (0, numSamples, startGain, endGain);
}

//==============================================================================
bool GramophonyAudioProcessor::hasEditor() const
{
    return true; // (change this to false if you choose to not supply an editor)
}

juce::AudioProcessorEditor* GramophonyAudioProcessor::createEditor()
{
    return new GramophonyAudioProcessorEditor (*this);
}

//==============================================================================
void GramophonyAudioProcessor::getStateInformation (juce::MemoryBlock& destData)
{
    // You should use this method to store your parameters in the memory block.
    // You could do that either as raw data, or use the XML or ValueTree classes
    // as intermediaries to make it easy to save and load complex data.
    auto state = apvts.copyState();
    std::unique_ptr<juce::XmlElement> xml (state.createXml());
    copyXmlToBinary (*xml, destData);
}

void GramophonyAudioProcessor::setStateInformation (const void* data, int sizeInBytes)
{
    // You should use this method to restore your parameters from this memory block,
    // whose contents will have been created by the getStateInformation() call.
    std::unique_ptr<juce::XmlElement> xmlState (getXmlFromBinary (data, sizeInBytes));

    if (xmlState.get() != nullptr)
        if (xmlState->hasTagName (apvts.state.getType()))
            apvts.replaceState (juce::ValueTree::fromXml (*xmlState));
}

void GramophonyAudioProcessor::resetSmoothers (double sampleRate)
{
    compressorThreshold_.reset (sampleRate, kParameterSmoothingSeconds);
    toneCentreHz_.reset (sampleRate, kParameterSmoothingSeconds);
    vibratoDepth_.reset (sampleRate, kParameterSmoothingSeconds);
    vibratoRate_.reset (sampleRate, kParameterSmoothingSeconds);
    mixControl_.reset (sampleRate, kParameterSmoothingSeconds);
    outputGainLinear_.reset (sampleRate, kOutputSmoothingSeconds);

    const auto* thresholdParam = apvts.getRawParameterValue (Parameters::compress);
    const auto* toneParam = apvts.getRawParameterValue (Parameters::tone);
    const auto* vibratoParam = apvts.getRawParameterValue (Parameters::vibrato);
    const auto* vibratoRateParam = apvts.getRawParameterValue (Parameters::vibratoRate);
    const auto* mixParam = apvts.getRawParameterValue (Parameters::mix);
    const auto* outputGainParam = apvts.getRawParameterValue (Parameters::outputGain);

    jassert (thresholdParam != nullptr && toneParam != nullptr && vibratoParam != nullptr && vibratoRateParam != nullptr
             && mixParam != nullptr && outputGainParam != nullptr);

    compressorThreshold_.setCurrentAndTargetValue (thresholdParam->load());
    toneCentreHz_.setCurrentAndTargetValue (toneParam->load());
    vibratoDepth_.setCurrentAndTargetValue (vibratoParam->load());
    vibratoRate_.setCurrentAndTargetValue (vibratoRateParam->load());
    mixControl_.setCurrentAndTargetValue (mixParam->load());
    outputGainLinear_.setCurrentAndTargetValue (juce::Decibels::decibelsToGain (outputGainParam->load()));

    lastToneHz_ = toneCentreHz_.getCurrentValue();
}

void GramophonyAudioProcessor::updateFilters (float centreFrequency)
{
    const auto sampleRate = juce::jmax (getSampleRate(), 1.0);
    const auto leftFrequency = juce::jmax (kMinimumBandPassHz, centreFrequency + kBandPassOffsetHz);
    const auto rightFrequency = juce::jmax (kMinimumBandPassHz, centreFrequency - kBandPassOffsetHz);

    auto leftCoefficients = juce::dsp::IIR::Coefficients<float>::makeBandPass (sampleRate, leftFrequency, kBandPassQLeft);
    auto rightCoefficients = juce::dsp::IIR::Coefficients<float>::makeBandPass (sampleRate, rightFrequency, kBandPassQRight);

    if (filter_ch1_.state == nullptr)
        filter_ch1_.state = leftCoefficients;
    else
        *filter_ch1_.state = *leftCoefficients;

    if (filter_ch2_.state == nullptr)
        filter_ch2_.state = rightCoefficients;
    else
        *filter_ch2_.state = *rightCoefficients;
}

juce::AudioProcessorValueTreeState::ParameterLayout GramophonyAudioProcessor::createParameters()
{
    std::vector<std::unique_ptr<juce::RangedAudioParameter>> parameters;

    parameters.push_back (std::make_unique<juce::AudioParameterFloat> (Parameters::compress, "Compress", 0.04f, 0.45f, 0.1f));
    parameters.push_back (std::make_unique<juce::AudioParameterFloat> (Parameters::vibrato, "Vibrato", 0.0f, 0.33f, 0.01f));
    parameters.push_back (std::make_unique<juce::AudioParameterFloat> (Parameters::vibratoRate, "Rate", 0.5f, 4.0f, 2.0f));
    parameters.push_back (std::make_unique<juce::AudioParameterFloat> (Parameters::tone, "Tone", 320.1f, 4700.0f, 2000.0f));
    parameters.push_back (std::make_unique<juce::AudioParameterFloat> (Parameters::mix, "Mix", 0.0f, 0.5f, 0.0f));
    parameters.push_back (std::make_unique<juce::AudioParameterFloat> (Parameters::outputGain, "Output Gain", -12.0f, 12.0f, 0.0f));
    return { parameters.begin(), parameters.end() };
}

//==============================================================================
// This creates new instances of the plugin..
juce::AudioProcessor* JUCE_CALLTYPE createPluginFilter()
{
    return new GramophonyAudioProcessor();
}
