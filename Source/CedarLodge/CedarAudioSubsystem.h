#pragma once

#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "CedarAudioSubsystem.generated.h"

class AActor;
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
 * Pure-C++ procedural sound bank using persistent 2D/3D UAudioComponents paired 1:1 with
 * USoundWaveProcedural voices at 48 kHz (zero runtime component allocations or resampling).
 */
UCLASS()
class CEDARLODGE_API UCedarAudioSubsystem : public UWorldSubsystem
{
	GENERATED_BODY()

public:
	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual void Initialize(FSubsystemCollectionBase& Collection) override;
	virtual void OnWorldBeginPlay(UWorld& InWorld) override;
	virtual void Deinitialize() override;

	void Play2D(ECedarSound Sound, float Volume = 1.f, float Pitch = 1.f);
	void PlayAtLocation(ECedarSound Sound, const FVector& Location, float Volume = 1.f, float Pitch = 1.f);

private:
	void BuildSoundBank();
	void EnsurePoolsReady();
	void CreateVoicePool(int32 Count, bool bSpatialize, TArray<TObjectPtr<USoundWaveProcedural>>& OutWaves,
		TArray<TObjectPtr<UAudioComponent>>& OutComps, TArray<double>& OutFreeAfter);
	int32 AcquireIdleSlot(const TArray<TObjectPtr<USoundWaveProcedural>>& Waves,
		const TArray<TObjectPtr<UAudioComponent>>& Comps, const TArray<double>& FreeAfter, int32& InOutNextIdx) const;
	void TriggerVoice(ECedarSound Sound, USoundWaveProcedural* Wave, UAudioComponent* Comp, double& OutFreeAfter,
		double Now, float Volume, float Pitch, const FVector* Location3D);

	TArray<TArray<uint8>> PcmBank;

	UPROPERTY()
	TObjectPtr<AActor> AudioHost;
	UPROPERTY()
	TObjectPtr<USoundAttenuation> ShotAttenuation;

	UPROPERTY()
	TArray<TObjectPtr<USoundWaveProcedural>> Waves2D;
	UPROPERTY()
	TArray<TObjectPtr<UAudioComponent>> Comps2D;
	TArray<double> FreeAfter2D;
	int32 NextIdx2D = 0;

	UPROPERTY()
	TArray<TObjectPtr<USoundWaveProcedural>> Waves3D;
	UPROPERTY()
	TArray<TObjectPtr<UAudioComponent>> Comps3D;
	TArray<double> FreeAfter3D;
	int32 NextIdx3D = 0;

	double LastBotShotAudioTime = -100.0;
};
