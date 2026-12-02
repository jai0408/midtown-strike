#pragma once

#include "CoreMinimal.h"
#include "Sound/SoundWaveProcedural.h"
#include "Subsystems/WorldSubsystem.h"
#include "CedarAudioSubsystem.generated.h"

class USoundAttenuation;

/** Synthesized procedural sound cues for combat and HUD feedback (zero Content/ audio assets required). */
enum class ECedarSound : uint8
{
	RifleShot,
	PistolShot,
	SniperShot,
	KnifeSwing,
	ReloadStart,
	ReloadFinish,
	HitMarker,
	HeadshotHit,
	KillConfirm,
	PlayerHurt,
	Count
};

/** Thread-safe counters shared between UCedarAudioSubsystem and active ISoundGenerator instances. */
struct FCedarAudioTelemetry
{
	TAtomic<int64> Play2DCalls{ 0 };
	TAtomic<int64> Play3DCalls{ 0 };
	TAtomic<int64> GeneratorsCreated{ 0 };
	TAtomic<int64> GeneratorsDestroyed{ 0 };
	TAtomic<int32> ActiveGenerators{ 0 };
	TAtomic<int64> BuffersRendered{ 0 };
	TAtomic<int32> PeakMilli{ 0 };
};

/**
 * Finite-length procedural SoundWave backed by an ISoundGenerator so AudioMixer marks
 * finished one-shots complete immediately instead of keeping voices stuck forever.
 */
UCLASS()
class CEDARLODGE_API UCedarSoundWave : public USoundWaveProcedural
{
	GENERATED_BODY()

public:
	void InitClip(TSharedPtr<const TArray<float>, ESPMode::ThreadSafe> InSamples,
		TSharedPtr<FCedarAudioTelemetry, ESPMode::ThreadSafe> InTelemetry, int32 SampleRateHz);

	virtual ISoundGeneratorPtr CreateSoundGenerator(const FSoundGeneratorInitParams& InParams) override;

private:
	TSharedPtr<const TArray<float>, ESPMode::ThreadSafe> FloatSamples;
	TSharedPtr<FCedarAudioTelemetry, ESPMode::ThreadSafe> Telemetry;
};

/**
 * Pure-C++ procedural sound bank producing finite ISoundGenerator voices at 48 kHz
 * so 2D player feedback and 3D gunfire play reliably on both Android and Mac.
 */
UCLASS()
class CEDARLODGE_API UCedarAudioSubsystem : public UWorldSubsystem
{
	GENERATED_BODY()

public:
	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual void Initialize(FSubsystemCollectionBase& Collection) override;
	virtual void Deinitialize() override;

	void Play2D(ECedarSound Sound, float Volume = 1.f, float Pitch = 1.f);
	void PlayAtLocation(ECedarSound Sound, const FVector& Location, float Volume = 1.f, float Pitch = 1.f);

private:
	void BuildSoundBank();
	void RegisterClip(ECedarSound Cue, TArray<float>&& Samples);

	UPROPERTY()
	TArray<TObjectPtr<UCedarSoundWave>> SoundWaves;

	UPROPERTY()
	TObjectPtr<USoundAttenuation> ShotAttenuation;

	TSharedPtr<FCedarAudioTelemetry, ESPMode::ThreadSafe> Telemetry;
	double LastBotShotAudioTime = -100.0;
};
