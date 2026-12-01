#include "CedarAudioSubsystem.h"

#include "Engine/Engine.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/GameplayStatics.h"
#include "Sound/SoundAttenuation.h"
#include "Sound/SoundGenerator.h"

DEFINE_LOG_CATEGORY_STATIC(LogCedarAudio, Log, All);

namespace
{
	constexpr int32 AudioSampleRate = 48000;   // matches Android OpenSLES & Mac CoreAudio native rate
	constexpr int32 GeneratorCallbackSamples = 1024;
	constexpr int32 MaxConcurrent2DVoices = 24;
	constexpr int32 MaxConcurrent3DVoices = 14;
	constexpr double MinBotShotAudioIntervalS = 0.055;
	constexpr float MaxAudibleDistanceCm = 7500.f;
	constexpr float AttenuationInnerRadiusCm = 600.f;
	constexpr float AttenuationFalloffCm = 7000.f;

	class FCedarClipGenerator final : public ISoundGenerator
	{
	public:
		FCedarClipGenerator(TSharedPtr<const TArray<float>, ESPMode::ThreadSafe> InSamples,
			TSharedPtr<FCedarAudioTelemetry, ESPMode::ThreadSafe> InTelemetry)
			: Samples(MoveTemp(InSamples))
			, Telemetry(MoveTemp(InTelemetry))
		{
			if (Telemetry.IsValid())
			{
				Telemetry->GeneratorsCreated.IncrementExchange();
				Telemetry->ActiveGenerators.IncrementExchange();
			}
		}

		virtual ~FCedarClipGenerator() override
		{
			if (Telemetry.IsValid())
			{
				Telemetry->ActiveGenerators.DecrementExchange();
				Telemetry->GeneratorsDestroyed.IncrementExchange();
			}
		}

		virtual int32 GetDesiredNumSamplesToRenderPerCallback() const override { return GeneratorCallbackSamples; }
		virtual int32 GetNumChannels() const override { return 1; }

		virtual int32 OnGenerateAudio(float* OutAudio, int32 NumSamples) override
		{
			if (!Samples.IsValid() || NumSamples <= 0)
			{
				return 0;
			}
			const int32 Total = Samples->Num();
			const int32 Remaining = FMath::Max(0, Total - Cursor);
			const int32 ToCopy = FMath::Min(NumSamples, Remaining);
			if (ToCopy > 0)
			{
				const float* Src = Samples->GetData() + Cursor;
				FMemory::Memcpy(OutAudio, Src, static_cast<SIZE_T>(ToCopy) * sizeof(float));
				Cursor += ToCopy;

				float LocalPeak = 0.f;
				for (int32 i = 0; i < ToCopy; ++i)
				{
					LocalPeak = FMath::Max(LocalPeak, FMath::Abs(Src[i]));
				}
				if (Telemetry.IsValid())
				{
					Telemetry->BuffersRendered.IncrementExchange();
					const int32 PeakMilli = FMath::RoundToInt(LocalPeak * 1000.f);
					int32 Prev = Telemetry->PeakMilli.Load();
					while (PeakMilli > Prev && !Telemetry->PeakMilli.CompareExchange(Prev, PeakMilli))
					{
					}
				}
			}
			return ToCopy;
		}

		virtual bool IsFinished() const override
		{
			return !Samples.IsValid() || Cursor >= Samples->Num();
		}

	private:
		TSharedPtr<const TArray<float>, ESPMode::ThreadSafe> Samples;
		TSharedPtr<FCedarAudioTelemetry, ESPMode::ThreadSafe> Telemetry;
		int32 Cursor = 0;
	};

	float AudioHashNoiseFloat(uint32& State)
	{
		State = State * 1664525u + 1013904223u;
		return static_cast<float>(State & 0xFFFFu) / 32768.f - 1.f;
	}

	void PadFloatClipToBlock(TArray<float>& Samples)
	{
		// Align clip length cleanly to callback blocks so the final buffer has no truncated read.
		const int32 Remainder = Samples.Num() % GeneratorCallbackSamples;
		const int32 Pad = (Samples.Num() == 0) ? GeneratorCallbackSamples : (Remainder == 0 ? 0 : GeneratorCallbackSamples - Remainder);
		if (Pad > 0)
		{
			Samples.AddZeroed(Pad);
		}
	}

	TArray<float> SynthGunshotFloat(float DurationS, float PunchHz, float PunchDecay, float CrackDecay, float BodyGain, uint32 Seed)
	{
		const int32 Count = FMath::Max(1, FMath::RoundToInt(DurationS * AudioSampleRate));
		TArray<float> Out;
		Out.Reserve(Count);
		uint32 Rng = Seed;
		float LpState = 0.f;
		float PrevNoise = 0.f;
		for (int32 i = 0; i < Count; ++i)
		{
			const float T = static_cast<float>(i) / static_cast<float>(AudioSampleRate);
			const float White = AudioHashNoiseFloat(Rng);
			const float HpNoise = White - PrevNoise * 0.55f;
			PrevNoise = White;
			LpState = LpState * 0.90f + White * 0.10f;

			const float CrackEnv = FMath::Exp(-T * CrackDecay);
			const float PunchEnv = FMath::Exp(-T * PunchDecay);
			const float Freq = PunchHz * FMath::Lerp(0.45f, 1.f, PunchEnv);
			const float Thump = FMath::Sin(2.f * PI * Freq * T) * PunchEnv * BodyGain;
			const float Signal = FMath::Tanh((HpNoise * CrackEnv * 0.95f + LpState * PunchEnv * 0.7f + Thump) * 1.35f);
			Out.Add(FMath::Clamp(Signal * 0.85f, -1.f, 1.f));
		}
		return Out;
	}

	TArray<float> SynthKnifeSwingFloat()
	{
		constexpr float DurationS = 0.14f;
		const int32 Count = FMath::RoundToInt(DurationS * AudioSampleRate);
		TArray<float> Out;
		Out.Reserve(Count);
		uint32 Rng = 0x91A3u;
		float Lp = 0.f;
		for (int32 i = 0; i < Count; ++i)
		{
			const float T = static_cast<float>(i) / static_cast<float>(AudioSampleRate);
			const float Norm = T / DurationS;
			const float Env = FMath::Sin(PI * Norm);
			const float Alpha = FMath::Lerp(0.06f, 0.24f, Env);
			Lp = Lp * (1.f - Alpha) + AudioHashNoiseFloat(Rng) * Alpha;
			Out.Add(FMath::Clamp(Lp * Env * 0.78f, -1.f, 1.f));
		}
		return Out;
	}

	TArray<float> SynthClickFloat(float DurationS, float ToneHz, float Decay, float NoiseMix, uint32 Seed)
	{
		const int32 Count = FMath::RoundToInt(DurationS * AudioSampleRate);
		TArray<float> Out;
		Out.Reserve(Count);
		uint32 Rng = Seed;
		for (int32 i = 0; i < Count; ++i)
		{
			const float T = static_cast<float>(i) / static_cast<float>(AudioSampleRate);
			const float Env = FMath::Exp(-T * Decay);
			const float Tone = FMath::Sin(2.f * PI * ToneHz * T) + 0.45f * FMath::Sin(2.f * PI * ToneHz * 2.3f * T);
			const float Sig = (Tone * (1.f - NoiseMix) + AudioHashNoiseFloat(Rng) * NoiseMix) * Env * 0.65f;
			Out.Add(FMath::Clamp(Sig, -1.f, 1.f));
		}
		return Out;
	}

	TArray<float> SynthKillChimeFloat()
	{
		constexpr float DurationS = 0.16f;
		const int32 Count = FMath::RoundToInt(DurationS * AudioSampleRate);
		TArray<float> Out;
		Out.Reserve(Count);
		for (int32 i = 0; i < Count; ++i)
		{
			const float T = static_cast<float>(i) / static_cast<float>(AudioSampleRate);
			const float Hz = T < 0.065f ? 880.f : 1320.f;
			const float Env = FMath::Exp(-T * 18.f) * FMath::Min(1.f, T / 0.004f);
			Out.Add(FMath::Clamp(FMath::Sin(2.f * PI * Hz * T) * Env * 0.50f, -1.f, 1.f));
		}
		return Out;
	}

	TArray<float> SynthPlayerHurtFloat()
	{
		constexpr float DurationS = 0.14f;
		const int32 Count = FMath::RoundToInt(DurationS * AudioSampleRate);
		TArray<float> Out;
		Out.Reserve(Count);
		uint32 Rng = 0x5512u;
		float Lp = 0.f;
		for (int32 i = 0; i < Count; ++i)
		{
			const float T = static_cast<float>(i) / static_cast<float>(AudioSampleRate);
			Lp = Lp * 0.90f + AudioHashNoiseFloat(Rng) * 0.10f;
			const float Env = FMath::Exp(-T * 24.f);
			const float Thud = FMath::Sin(2.f * PI * 95.f * T) * 0.7f;
			const float Sig = FMath::Tanh((Thud + Lp * 0.6f) * Env * 1.4f);
			Out.Add(FMath::Clamp(Sig * 0.85f, -1.f, 1.f));
		}
		return Out;
	}
}

void UCedarSoundWave::InitClip(TSharedPtr<const TArray<float>, ESPMode::ThreadSafe> InSamples,
	TSharedPtr<FCedarAudioTelemetry, ESPMode::ThreadSafe> InTelemetry, int32 SampleRateHz)
{
	FloatSamples = MoveTemp(InSamples);
	Telemetry = MoveTemp(InTelemetry);

	bProcedural = true;
	DecompressionType = DTYPE_Procedural;
	SetSampleRate(static_cast<uint32>(SampleRateHz));
	NumChannels = 1;
	bLooping = false;
	VirtualizationMode = EVirtualizationMode::Disabled;
	SoundGroup = SOUNDGROUP_Effects;
	Volume = 1.f;
	Pitch = 1.f;
	const int32 SampleCount = FloatSamples.IsValid() ? FloatSamples->Num() : SampleRateHz / 10;
	Duration = static_cast<float>(SampleCount) / static_cast<float>(FMath::Max(1, SampleRateHz));
}

ISoundGeneratorPtr UCedarSoundWave::CreateSoundGenerator(const FSoundGeneratorInitParams& InParams)
{
	return MakeShared<FCedarClipGenerator>(FloatSamples, Telemetry);
}

bool UCedarAudioSubsystem::ShouldCreateSubsystem(UObject* Outer) const
{
	const UWorld* World = Cast<UWorld>(Outer);
	return World && World->IsGameWorld();
}

void UCedarAudioSubsystem::Initialize(FSubsystemCollectionBase& Collection)
{
	Super::Initialize(Collection);
	Telemetry = MakeShared<FCedarAudioTelemetry, ESPMode::ThreadSafe>();
	BuildSoundBank();

	ShotAttenuation = NewObject<USoundAttenuation>(this);
	if (ShotAttenuation)
	{
		ShotAttenuation->Attenuation.bAttenuate = true;
		ShotAttenuation->Attenuation.bSpatialize = true;
		ShotAttenuation->Attenuation.AttenuationShape = EAttenuationShape::Sphere;
		ShotAttenuation->Attenuation.AttenuationShapeExtents = FVector(AttenuationInnerRadiusCm, 0.f, 0.f);
		ShotAttenuation->Attenuation.FalloffDistance = AttenuationFalloffCm;
	}
}

void UCedarAudioSubsystem::Deinitialize()
{
	if (Telemetry.IsValid())
	{
		UE_LOG(LogCedarAudio, Warning,
			TEXT("CEDAR_AUDIO play2d=%lld play3d=%lld created=%lld finished=%lld active=%d buffers=%lld peak=%.2f"),
			Telemetry->Play2DCalls.Load(),
			Telemetry->Play3DCalls.Load(),
			Telemetry->GeneratorsCreated.Load(),
			Telemetry->GeneratorsDestroyed.Load(),
			Telemetry->ActiveGenerators.Load(),
			Telemetry->BuffersRendered.Load(),
			static_cast<float>(Telemetry->PeakMilli.Load()) / 1000.f);
	}
	SoundWaves.Reset();
	ShotAttenuation = nullptr;
	Telemetry.Reset();
	Super::Deinitialize();
}

void UCedarAudioSubsystem::RegisterClip(ECedarSound Cue, TArray<float>&& Samples)
{
	const int32 Idx = static_cast<int32>(Cue);
	if (!SoundWaves.IsValidIndex(Idx))
	{
		return;
	}
	PadFloatClipToBlock(Samples);
	TSharedPtr<const TArray<float>, ESPMode::ThreadSafe> SharedSamples = MakeShared<const TArray<float>, ESPMode::ThreadSafe>(MoveTemp(Samples));
	UCedarSoundWave* Wave = NewObject<UCedarSoundWave>(this);
	if (Wave)
	{
		Wave->InitClip(MoveTemp(SharedSamples), Telemetry, AudioSampleRate);
		SoundWaves[Idx] = Wave;
	}
}

void UCedarAudioSubsystem::BuildSoundBank()
{
	SoundWaves.SetNum(static_cast<int32>(ECedarSound::Count));
	RegisterClip(ECedarSound::RifleShot, SynthGunshotFloat(0.16f, 155.f, 26.f, 24.f, 0.85f, 0x1357u));
	RegisterClip(ECedarSound::PistolShot, SynthGunshotFloat(0.12f, 220.f, 34.f, 32.f, 0.70f, 0x2468u));
	RegisterClip(ECedarSound::SniperShot, SynthGunshotFloat(0.32f, 110.f, 12.f, 13.f, 1.15f, 0x9988u));
	RegisterClip(ECedarSound::KnifeSwing, SynthKnifeSwingFloat());
	RegisterClip(ECedarSound::ReloadStart, SynthClickFloat(0.09f, 520.f, 45.f, 0.55f, 0x4111u));
	RegisterClip(ECedarSound::ReloadFinish, SynthClickFloat(0.10f, 760.f, 38.f, 0.45f, 0x4222u));
	RegisterClip(ECedarSound::HitMarker, SynthClickFloat(0.055f, 1650.f, 75.f, 0.15f, 0x7111u));
	RegisterClip(ECedarSound::HeadshotHit, SynthClickFloat(0.13f, 2450.f, 28.f, 0.10f, 0x7222u));
	RegisterClip(ECedarSound::KillConfirm, SynthKillChimeFloat());
	RegisterClip(ECedarSound::PlayerHurt, SynthPlayerHurtFloat());
}

void UCedarAudioSubsystem::Play2D(ECedarSound Sound, float Volume, float Pitch)
{
	const UWorld* World = GetWorld();
	const int32 Idx = static_cast<int32>(Sound);
	if (World == nullptr || !GEngine || !GEngine->UseSound() || !SoundWaves.IsValidIndex(Idx) || !IsValid(SoundWaves[Idx]))
	{
		return;
	}
	if (Telemetry.IsValid() && Telemetry->ActiveGenerators.Load() >= MaxConcurrent2DVoices)
	{
		return;
	}
	if (Telemetry.IsValid())
	{
		Telemetry->Play2DCalls.IncrementExchange();
	}
	UGameplayStatics::PlaySound2D(World, SoundWaves[Idx].Get(), Volume, Pitch, 0.f, nullptr, nullptr, true);
}

void UCedarAudioSubsystem::PlayAtLocation(ECedarSound Sound, const FVector& Location, float Volume, float Pitch)
{
	const UWorld* World = GetWorld();
	const int32 Idx = static_cast<int32>(Sound);
	if (World == nullptr || !GEngine || !GEngine->UseSound() || !SoundWaves.IsValidIndex(Idx) || !IsValid(SoundWaves[Idx]))
	{
		return;
	}
	const double Now = World->GetRealTimeSeconds();
	if (Now - LastBotShotAudioTime < MinBotShotAudioIntervalS)
	{
		return;
	}
	if (Telemetry.IsValid() && Telemetry->ActiveGenerators.Load() >= MaxConcurrent3DVoices)
	{
		return;
	}
	if (const APlayerController* PC = World->GetFirstPlayerController())
	{
		FVector CamLoc;
		FRotator CamRot;
		PC->GetPlayerViewPoint(CamLoc, CamRot);
		if (FVector::DistSquared(CamLoc, Location) > FMath::Square(MaxAudibleDistanceCm))
		{
			return;
		}
	}
	LastBotShotAudioTime = Now;
	if (Telemetry.IsValid())
	{
		Telemetry->Play3DCalls.IncrementExchange();
	}
	UGameplayStatics::PlaySoundAtLocation(World, SoundWaves[Idx].Get(), Location, FRotator::ZeroRotator,
		Volume, Pitch, 0.f, ShotAttenuation, nullptr, nullptr);
}
