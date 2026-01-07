/*
  ==============================================================================

    This file contains the basic framework code for a JUCE plugin processor.

  ==============================================================================
*/

#include "PluginProcessor.h"
#include "PluginEditor.h"
#include <cmath>

const float gate_threshold = 0.005;

//==============================================================================
WaveFolderAudioProcessor::WaveFolderAudioProcessor()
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

WaveFolderAudioProcessor::~WaveFolderAudioProcessor()
{
}

//==============================================================================
const juce::String WaveFolderAudioProcessor::getName() const
{
    return JucePlugin_Name;
}

bool WaveFolderAudioProcessor::acceptsMidi() const
{
#if JucePlugin_WantsMidiInput
    return true;
#else
    return false;
#endif
}

bool WaveFolderAudioProcessor::producesMidi() const
{
#if JucePlugin_ProducesMidiOutput
    return true;
#else
    return false;
#endif
}

bool WaveFolderAudioProcessor::isMidiEffect() const
{
#if JucePlugin_IsMidiEffect
    return true;
#else
    return false;
#endif
}

double WaveFolderAudioProcessor::getTailLengthSeconds() const
{
    return 0.0;
}

int WaveFolderAudioProcessor::getNumPrograms()
{
    return 1; // NB: some hosts don't cope very well if you tell them there are 0 programs,
        // so this should be at least 1, even if you're not really implementing programs.
}

int WaveFolderAudioProcessor::getCurrentProgram()
{
    return 0;
}

void WaveFolderAudioProcessor::setCurrentProgram (int index)
{
}

const juce::String WaveFolderAudioProcessor::getProgramName (int index)
{
    return {};
}

void WaveFolderAudioProcessor::changeProgramName (int index, const juce::String& newName)
{
}

//==============================================================================
void WaveFolderAudioProcessor::prepareToPlay (double sampleRate, int samplesPerBlock)
{
    const auto smoothingTimeSeconds = parameterSmoothingTime;

    input_gain_.reset (sampleRate, smoothingTimeSeconds);
    threshold_.reset (sampleRate, smoothingTimeSeconds);
    bias_.reset (sampleRate, smoothingTimeSeconds);
    output_gain_.reset (sampleRate, smoothingTimeSeconds);
    dry_wet_.reset (sampleRate, smoothingTimeSeconds);
    gain_lfo_volume_.reset (sampleRate, smoothingTimeSeconds);
    thr_lfo_volume_.reset (sampleRate, smoothingTimeSeconds);
    bias_lfo_volume_.reset (sampleRate, smoothingTimeSeconds);

    input_gain_.setCurrentAndTargetValue (apvts.getRawParameterValue ("GAIN")->load());
    threshold_.setCurrentAndTargetValue (apvts.getRawParameterValue ("THRESHOLD")->load());
    bias_.setCurrentAndTargetValue (apvts.getRawParameterValue ("BIAS")->load());
    output_gain_.setCurrentAndTargetValue (apvts.getRawParameterValue ("VOLUME")->load());
    dry_wet_.setCurrentAndTargetValue (apvts.getRawParameterValue ("DRY_WET_MIX")->load());
    gain_lfo_volume_.setCurrentAndTargetValue (apvts.getRawParameterValue ("GAIN_LFO_DEPTH")->load());
    thr_lfo_volume_.setCurrentAndTargetValue (apvts.getRawParameterValue ("THR_LFO_DEPTH")->load());
    bias_lfo_volume_.setCurrentAndTargetValue (apvts.getRawParameterValue ("BIAS_LFO_DEPTH")->load());

    //prepare lfos
    juce::dsp::ProcessSpec lfo_spec = { sampleRate, samplesPerBlock, getMainBusNumOutputChannels() };
    gain_lfo_.prepare (lfo_spec);
    gain_lfo_.initialise ([] (float x) { return std::sin (x); }, 128);

    juce::dsp::ProcessSpec lfo_spec2 = { sampleRate, samplesPerBlock, getMainBusNumOutputChannels() };
    thr_lfo_.prepare (lfo_spec2);
    thr_lfo_.initialise ([] (float x) { return std::sin (x); }, 128);

    juce::dsp::ProcessSpec lfo_spec3 = { sampleRate, samplesPerBlock, getMainBusNumOutputChannels() };
    bias_lfo_.prepare (lfo_spec3);
    bias_lfo_.initialise ([] (float x) { return std::sin (x); }, 128);
}

void WaveFolderAudioProcessor::releaseResources()
{
    // When playback stops, you can use this as an opportunity to free up any
    // spare memory, etc.
}

#ifndef JucePlugin_PreferredChannelConfigurations
bool WaveFolderAudioProcessor::isBusesLayoutSupported (const BusesLayout& layouts) const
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

void WaveFolderAudioProcessor::processBlock (juce::AudioBuffer<float>& buffer, juce::MidiBuffer& midiMessages)
{
    juce::ScopedNoDenormals noDenormals;
    auto totalNumInputChannels = getTotalNumInputChannels();
    auto totalNumOutputChannels = getTotalNumOutputChannels();

    for (auto i = totalNumInputChannels; i < totalNumOutputChannels; ++i)
    {
        buffer.clear (i, 0, buffer.getNumSamples());
    }

    const auto* gainParam = apvts.getRawParameterValue ("GAIN");
    const auto* biasParam = apvts.getRawParameterValue ("BIAS");
    const auto* thresholdParam = apvts.getRawParameterValue ("THRESHOLD");
    const auto* volumeParam = apvts.getRawParameterValue ("VOLUME");
    const auto* gainLfoRate = apvts.getRawParameterValue ("GAIN_LFO_RATE");
    const auto* gainLfoDepth = apvts.getRawParameterValue ("GAIN_LFO_DEPTH");
    const auto* thresholdLfoRate = apvts.getRawParameterValue ("THR_LFO_RATE");
    const auto* thresholdLfoDepth = apvts.getRawParameterValue ("THR_LFO_DEPTH");
    const auto* biasLfoRate = apvts.getRawParameterValue ("BIAS_LFO_RATE");
    const auto* biasLfoDepth = apvts.getRawParameterValue ("BIAS_LFO_DEPTH");
    const auto* dryWetParam = apvts.getRawParameterValue ("DRY_WET_MIX");

    input_gain_.setTargetValue (gainParam->load());
    threshold_.setTargetValue (thresholdParam->load());
    bias_.setTargetValue (biasParam->load());
    output_gain_.setTargetValue (volumeParam->load());
    dry_wet_.setTargetValue (dryWetParam->load());

    gain_lfo_.setFrequency (gainLfoRate->load());
    thr_lfo_.setFrequency (thresholdLfoRate->load());
    bias_lfo_.setFrequency (biasLfoRate->load());
    gain_lfo_volume_.setTargetValue (gainLfoDepth->load());
    thr_lfo_volume_.setTargetValue (thresholdLfoDepth->load());
    bias_lfo_volume_.setTargetValue (biasLfoDepth->load());

    // Handle the audio buffer for each channel
    for (int sample = 0; sample < buffer.getNumSamples(); ++sample)
    {
        const float gain_lfo_offset = gain_lfo_.processSample (0.0f) * gain_lfo_volume_.getNextValue();
        const float thr_lfo_offset = thr_lfo_.processSample (0.0f) * thr_lfo_volume_.getNextValue();
        const float bias_lfo_offset = bias_lfo_.processSample (0.0f) * bias_lfo_volume_.getNextValue();

        const float threshold = threshold_.getNextValue() + thr_lfo_offset;
        const float bias = bias_.getNextValue() + bias_lfo_offset;
        const float input_gain = input_gain_.getNextValue() + gain_lfo_offset;
        const float output_gain = output_gain_.getNextValue();
        const float dry_wet_mix = dry_wet_.getNextValue();

        for (int channel = 0; channel < totalNumInputChannels; ++channel)
        {
            auto* channelData = buffer.getWritePointer (channel);

            const float dry_sample = channelData[sample];
            const float biasedSample = dry_sample + bias;

            // Do not add any effects if volume is too low to prevent LFOs from leaking.
            if (std::abs (biasedSample) < gate_threshold)
            {
                continue;
            }

            // Process the signal using parameters
            float processed = (dry_sample * input_gain) + bias;
            // Positive side of waveform
            if (processed > threshold)
            {
                processed = 2.0f * threshold - processed;
            }
            // Negative side of waveform
            if (processed < 0 - threshold)
            {
                processed = 2.0f * (0.0f - threshold) - processed;
            }
            // Crossfade between wet signal and dry signal
            channelData[sample] = (processed * dry_wet_mix + dry_sample * (1.0f - dry_wet_mix)) * output_gain;
        }
    }
}

//==============================================================================
bool WaveFolderAudioProcessor::hasEditor() const
{
    return true; // (change this to false if you choose to not supply an editor)
}

juce::AudioProcessorEditor* WaveFolderAudioProcessor::createEditor()
{
    return new WaveFolderAudioProcessorEditor (*this);
}

//==============================================================================
void WaveFolderAudioProcessor::getStateInformation (juce::MemoryBlock& destData)
{
    // You should use this method to store your parameters in the memory block.
    // You could do that either as raw data, or use the XML or ValueTree classes
    // as intermediaries to make it easy to save and load complex data.
    auto state = apvts.copyState();
    std::unique_ptr<juce::XmlElement> xml (state.createXml());
    copyXmlToBinary (*xml, destData);
}

void WaveFolderAudioProcessor::setStateInformation (const void* data, int sizeInBytes)
{
    // You should use this method to restore your parameters from this memory block,
    // whose contents will have been created by the getStateInformation() call.
    std::unique_ptr<juce::XmlElement> xmlState (getXmlFromBinary (data, sizeInBytes));

    if (xmlState.get() != nullptr)
        if (xmlState->hasTagName (apvts.state.getType()))
            apvts.replaceState (juce::ValueTree::fromXml (*xmlState));
}

juce::AudioProcessorValueTreeState::ParameterLayout WaveFolderAudioProcessor::createParameters()
{
    std::vector<std::unique_ptr<juce::RangedAudioParameter>> parameters;

    parameters.push_back (std::make_unique<juce::AudioParameterFloat> ("GAIN", "Gain", 0.0f, 2.0f, 1.0f));
    parameters.push_back (std::make_unique<juce::AudioParameterFloat> ("BIAS", "Bias", -0.5f, 0.5f, 0.0f));
    parameters.push_back (std::make_unique<juce::AudioParameterFloat> ("THRESHOLD", "Threshold", 0.0f, 0.5f, 0.1f));
    parameters.push_back (std::make_unique<juce::AudioParameterFloat> ("VOLUME", "Volume", 0.0f, 2.0f, 1.0f));
    parameters.push_back (std::make_unique<juce::AudioParameterFloat> ("GAIN_LFO_RATE", "Rate", 0.01f, 10.0f, 1.0f));
    parameters.push_back (std::make_unique<juce::AudioParameterFloat> ("GAIN_LFO_DEPTH", "Depth", 0.0f, 0.2f, 0.0f));
    parameters.push_back (std::make_unique<juce::AudioParameterFloat> ("THR_LFO_RATE", "Rate", 0.01f, 10.0f, 1.0f));
    parameters.push_back (std::make_unique<juce::AudioParameterFloat> ("THR_LFO_DEPTH", "Depth", 0.0f, 0.2f, 0.01f));
    parameters.push_back (std::make_unique<juce::AudioParameterFloat> ("BIAS_LFO_RATE", "Rate", 0.01f, 10.0f, 1.0f));
    parameters.push_back (std::make_unique<juce::AudioParameterFloat> ("BIAS_LFO_DEPTH", "Depth", 0.0f, 0.2f, 0.0f));
    parameters.push_back (std::make_unique<juce::AudioParameterFloat> ("DRY_WET_MIX", "Mix", 0.0f, 1.0f, 1.0f));
    return { parameters.begin(), parameters.end() };
}

//==============================================================================
// This creates new instances of the plugin..
juce::AudioProcessor* JUCE_CALLTYPE createPluginFilter()
{
    return new WaveFolderAudioProcessor();
}
