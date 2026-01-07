/*
  ==============================================================================

    This file contains the basic framework code for a JUCE plugin processor.

  ==============================================================================
*/

#pragma once

#include <JuceHeader.h>

namespace Parameters
{
inline constexpr auto compress = "COMPRESS";
inline constexpr auto vibrato = "VIBRATO";
inline constexpr auto vibratoRate = "VIBRATO_RATE";
inline constexpr auto tone = "TONE";
inline constexpr auto mix = "MIX";
inline constexpr auto outputGain = "OUTPUT_GAIN";
} // namespace Parameters

//==============================================================================
/**
*/
class GramophonyAudioProcessor : public juce::AudioProcessor
{
public:
    //==============================================================================
    GramophonyAudioProcessor();
    ~GramophonyAudioProcessor() override;

    //==============================================================================
    void prepareToPlay (double sampleRate, int samplesPerBlock) override;
    void releaseResources() override;

#ifndef JucePlugin_PreferredChannelConfigurations
    bool isBusesLayoutSupported (const BusesLayout& layouts) const override;
#endif

    void processBlock (juce::AudioBuffer<float>&, juce::MidiBuffer&) override;

    //==============================================================================
    juce::AudioProcessorEditor* createEditor() override;
    bool hasEditor() const override;

    //==============================================================================
    const juce::String getName() const override;

    bool acceptsMidi() const override;
    bool producesMidi() const override;
    bool isMidiEffect() const override;
    double getTailLengthSeconds() const override;

    //==============================================================================
    int getNumPrograms() override;
    int getCurrentProgram() override;
    void setCurrentProgram (int index) override;
    const juce::String getProgramName (int index) override;
    void changeProgramName (int index, const juce::String& newName) override;

    //==============================================================================
    void getStateInformation (juce::MemoryBlock& destData) override;
    void setStateInformation (const void* data, int sizeInBytes) override;

    juce::AudioProcessorValueTreeState apvts;

private:
    juce::AudioProcessorValueTreeState::ParameterLayout createParameters();
    void resetSmoothers (double sampleRate);
    void updateFilters (float centreFrequency);

    juce::dsp::Chorus<float> chorus_;
    juce::dsp::IIR::Filter<float> filter_ch1_;
    juce::dsp::IIR::Filter<float> filter_ch2_;
    juce::dsp::DryWetMixer<float> mix_;
    juce::SmoothedValue<float, juce::ValueSmoothingTypes::Linear> compressorThreshold_;
    juce::SmoothedValue<float, juce::ValueSmoothingTypes::Linear> toneCentreHz_;
    juce::SmoothedValue<float, juce::ValueSmoothingTypes::Linear> vibratoDepth_;
    juce::SmoothedValue<float, juce::ValueSmoothingTypes::Linear> vibratoRate_;
    juce::SmoothedValue<float, juce::ValueSmoothingTypes::Linear> mixControl_;
    juce::SmoothedValue<float, juce::ValueSmoothingTypes::Linear> outputGainLinear_;
    float lastToneHz_ { 0.0f };

    //==============================================================================
    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR (GramophonyAudioProcessor)
};
