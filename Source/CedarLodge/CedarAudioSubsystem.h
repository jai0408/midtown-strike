#pragma once

#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "CedarAudioSubsystem.generated.h"

class UAudioComponent;
class USoundAttenuation;
class USoundWaveProcedural;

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

/**
 * Pure-C++ procedural sound bank using pooled USoundWaveProcedural voices and 3D spatial attenuation.
 * Synthesizes 16-bit mono 22050 Hz PCM waveforms once at world startup.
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
	void InitVoicePool();
	int32 AcquireIdleVoice(ECedarSound Sound);

	TArray<TArray<uint8>> PcmBank;

	UPROPERTY()
	TArray<TObjectPtr<USoundWaveProcedural>> VoicePool;

	UPROPERTY()
	TObjectPtr<USoundAttenuation> ShotAttenuation;

	TArray<TWeakObjectPtr<UAudioComponent>> VoiceComponents;
	TArray<double> VoiceFreeAfterTime;
	int32 NextVoiceIndex = 0;
};
