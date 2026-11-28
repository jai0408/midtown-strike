#include "CedarAudioSubsystem.h"

#include "Components/AudioComponent.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/GameplayStatics.h"
#include "Sound/SoundAttenuation.h"
#include "Sound/SoundWaveProcedural.h"

namespace
{
	constexpr int32 AudioSampleRate = 22050;
	constexpr int32 AudioVoicePoolSize = 32;
	constexpr int32 AudioQuantumBytes = 2048;
	constexpr double VoiceReuseSafetyMarginS = 0.75;
	constexpr float MaxAudibleDistanceCm = 7500.f;
	constexpr float AttenuationInnerRadiusCm = 600.f;
	constexpr float AttenuationFalloffCm = 7000.f;
	constexpr float PcmMaxAmplitude = 28000.f;

	float AudioHashNoise(uint32& State)
	{
		State = State * 1664525u + 1013904223u;
		return static_cast<float>(State & 0xFFFFu) / 32768.f - 1.f;
	}

	void WritePcmSample(TArray<uint8>& OutBytes, float Sample)
	{
		const int32 Clamped = FMath::Clamp(FMath::RoundToInt(Sample * PcmMaxAmplitude), -32767, 32767);
		const int16 Val = static_cast<int16>(Clamped);
		OutBytes.Add(static_cast<uint8>(Val & 0xFF));
		OutBytes.Add(static_cast<uint8>((Val >> 8) & 0xFF));
	}

	void PadPcmToQuantum(TArray<uint8>& Bytes)
	{
		// Pad to an exact multiple of the mixer's 2048-byte read quantum so partial reads never occur.
		const int32 Remainder = Bytes.Num() % AudioQuantumBytes;
		const int32 Pad = (Bytes.Num() == 0) ? AudioQuantumBytes : (Remainder == 0 ? 0 : AudioQuantumBytes - Remainder);
		if (Pad > 0)
		{
			Bytes.AddZeroed(Pad);
		}
	}

	TArray<uint8> SynthGunshot(float DurationS, float PunchHz, float PunchDecay, float CrackDecay, float BodyGain, uint32 Seed)
	{
		const int32 Count = FMath::Max(1, FMath::RoundToInt(DurationS * AudioSampleRate));
		TArray<uint8> Bytes;
		Bytes.Reserve(Count * 2);
		uint32 Rng = Seed;
		float LpState = 0.f;
		float PrevNoise = 0.f;
		for (int32 i = 0; i < Count; ++i)
		{
			const float T = static_cast<float>(i) / static_cast<float>(AudioSampleRate);
			const float White = AudioHashNoise(Rng);
			// Band-shaped noise for the supersonic crack + low-passed body thump.
			const float HpNoise = White - PrevNoise * 0.55f;
			PrevNoise = White;
			LpState = LpState * 0.86f + White * 0.14f;

			const float CrackEnv = FMath::Exp(-T * CrackDecay);
			const float PunchEnv = FMath::Exp(-T * PunchDecay);
			const float Freq = PunchHz * FMath::Lerp(0.45f, 1.f, PunchEnv);
			const float Thump = FMath::Sin(2.f * PI * Freq * T) * PunchEnv * BodyGain;
			const float Signal = FMath::Tanh((HpNoise * CrackEnv * 0.95f + LpState * PunchEnv * 0.7f + Thump) * 1.35f);
			WritePcmSample(Bytes, Signal);
		}
		return Bytes;
	}

	TArray<uint8> SynthKnifeSwing()
	{
		constexpr float DurationS = 0.14f;
		const int32 Count = FMath::RoundToInt(DurationS * AudioSampleRate);
		TArray<uint8> Bytes;
		Bytes.Reserve(Count * 2);
		uint32 Rng = 0x91A3u;
		float Lp = 0.f;
		for (int32 i = 0; i < Count; ++i)
		{
			const float T = static_cast<float>(i) / static_cast<float>(AudioSampleRate);
			const float Norm = T / DurationS;
			const float Env = FMath::Sin(PI * Norm);
			const float Alpha = FMath::Lerp(0.12f, 0.42f, Env);
			Lp = Lp * (1.f - Alpha) + AudioHashNoise(Rng) * Alpha;
			WritePcmSample(Bytes, Lp * Env * 0.85f);
		}
		return Bytes;
	}

	TArray<uint8> SynthClick(float DurationS, float ToneHz, float Decay, float NoiseMix, uint32 Seed)
	{
		const int32 Count = FMath::RoundToInt(DurationS * AudioSampleRate);
		TArray<uint8> Bytes;
		Bytes.Reserve(Count * 2);
		uint32 Rng = Seed;
		for (int32 i = 0; i < Count; ++i)
		{
			const float T = static_cast<float>(i) / static_cast<float>(AudioSampleRate);
			const float Env = FMath::Exp(-T * Decay);
			const float Tone = FMath::Sin(2.f * PI * ToneHz * T) + 0.45f * FMath::Sin(2.f * PI * ToneHz * 2.3f * T);
			const float Sig = (Tone * (1.f - NoiseMix) + AudioHashNoise(Rng) * NoiseMix) * Env * 0.75f;
			WritePcmSample(Bytes, Sig);
		}
		return Bytes;
	}

	TArray<uint8> SynthKillChime()
	{
		constexpr float DurationS = 0.16f;
		const int32 Count = FMath::RoundToInt(DurationS * AudioSampleRate);
		TArray<uint8> Bytes;
		Bytes.Reserve(Count * 2);
		for (int32 i = 0; i < Count; ++i)
		{
			const float T = static_cast<float>(i) / static_cast<float>(AudioSampleRate);
			const float Hz = T < 0.065f ? 880.f : 1320.f;
			const float Env = FMath::Exp(-T * 18.f) * FMath::Min(1.f, T / 0.004f);
			WritePcmSample(Bytes, FMath::Sin(2.f * PI * Hz * T) * Env * 0.55f);
		}
		return Bytes;
	}

	TArray<uint8> SynthPlayerHurt()
	{
		constexpr float DurationS = 0.14f;
		const int32 Count = FMath::RoundToInt(DurationS * AudioSampleRate);
		TArray<uint8> Bytes;
		Bytes.Reserve(Count * 2);
		uint32 Rng = 0x5512u;
		float Lp = 0.f;
		for (int32 i = 0; i < Count; ++i)
		{
			const float T = static_cast<float>(i) / static_cast<float>(AudioSampleRate);
			Lp = Lp * 0.85f + AudioHashNoise(Rng) * 0.15f;
			const float Env = FMath::Exp(-T * 24.f);
			const float Thud = FMath::Sin(2.f * PI * 95.f * T) * 0.7f;
			WritePcmSample(Bytes, FMath::Tanh((Thud + Lp * 0.6f) * Env * 1.4f));
		}
		return Bytes;
	}
}

bool UCedarAudioSubsystem::ShouldCreateSubsystem(UObject* Outer) const
{
	const UWorld* World = Cast<UWorld>(Outer);
	return World && World->IsGameWorld();
}

void UCedarAudioSubsystem::Initialize(FSubsystemCollectionBase& Collection)
{
	Super::Initialize(Collection);
	BuildSoundBank();
	InitVoicePool();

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
	for (TWeakObjectPtr<UAudioComponent>& Comp : VoiceComponents)
	{
		if (UAudioComponent* AudioComp = Comp.Get())
		{
			AudioComp->Stop();
		}
	}
	VoiceComponents.Reset();
	VoiceFreeAfterTime.Reset();
	VoicePool.Reset();
	PcmBank.Reset();
	ShotAttenuation = nullptr;
	Super::Deinitialize();
}

void UCedarAudioSubsystem::BuildSoundBank()
{
	PcmBank.SetNum(static_cast<int32>(ECedarSound::Count));
	PcmBank[static_cast<int32>(ECedarSound::RifleShot)] = SynthGunshot(0.16f, 155.f, 26.f, 24.f, 0.85f, 0x1357u);
	PcmBank[static_cast<int32>(ECedarSound::PistolShot)] = SynthGunshot(0.12f, 220.f, 34.f, 32.f, 0.70f, 0x2468u);
	PcmBank[static_cast<int32>(ECedarSound::SniperShot)] = SynthGunshot(0.32f, 110.f, 12.f, 13.f, 1.15f, 0x9988u);
	PcmBank[static_cast<int32>(ECedarSound::KnifeSwing)] = SynthKnifeSwing();
	PcmBank[static_cast<int32>(ECedarSound::ReloadStart)] = SynthClick(0.09f, 520.f, 45.f, 0.55f, 0x4111u);
	PcmBank[static_cast<int32>(ECedarSound::ReloadFinish)] = SynthClick(0.10f, 760.f, 38.f, 0.45f, 0x4222u);
	PcmBank[static_cast<int32>(ECedarSound::HitMarker)] = SynthClick(0.055f, 1650.f, 75.f, 0.15f, 0x7111u);
	PcmBank[static_cast<int32>(ECedarSound::HeadshotHit)] = SynthClick(0.13f, 2450.f, 28.f, 0.10f, 0x7222u);
	PcmBank[static_cast<int32>(ECedarSound::KillConfirm)] = SynthKillChime();
	PcmBank[static_cast<int32>(ECedarSound::PlayerHurt)] = SynthPlayerHurt();

	for (TArray<uint8>& Pcm : PcmBank)
	{
		PadPcmToQuantum(Pcm);
	}
}

void UCedarAudioSubsystem::InitVoicePool()
{
	VoicePool.Reserve(AudioVoicePoolSize);
	for (int32 i = 0; i < AudioVoicePoolSize; ++i)
	{
		USoundWaveProcedural* Voice = NewObject<USoundWaveProcedural>(this);
		if (Voice)
		{
			Voice->SetSampleRate(AudioSampleRate);
			Voice->NumChannels = 1;
			Voice->bLooping = false;
			Voice->SoundGroup = SOUNDGROUP_Effects;
			Voice->bCanProcessAsync = false;
			VoicePool.Add(Voice);
		}
	}
	VoiceComponents.SetNum(VoicePool.Num());
	VoiceFreeAfterTime.Init(0.0, VoicePool.Num());
}

int32 UCedarAudioSubsystem::AcquireIdleVoice(ECedarSound Sound)
{
	if (!GEngine || !GEngine->UseSound() || VoicePool.Num() == 0)
	{
		return INDEX_NONE;
	}
	const int32 SoundIdx = static_cast<int32>(Sound);
	if (!PcmBank.IsValidIndex(SoundIdx) || PcmBank[SoundIdx].Num() == 0)
	{
		return INDEX_NONE;
	}

	const UWorld* World = GetWorld();
	const double Now = World ? World->GetRealTimeSeconds() : 0.0;
	const int32 PoolCount = VoicePool.Num();
	int32 ChosenIdx = INDEX_NONE;
	for (int32 Offset = 0; Offset < PoolCount; ++Offset)
	{
		const int32 Idx = (NextVoiceIndex + Offset) % PoolCount;
		const UAudioComponent* ActiveComp = VoiceComponents[Idx].Get();
		// Never reset or reuse a USoundWaveProcedural while the audio mixer thread may still be reading from it.
		if (VoicePool[Idx] != nullptr && (!ActiveComp || !ActiveComp->IsPlaying()) && Now >= VoiceFreeAfterTime[Idx])
		{
			ChosenIdx = Idx;
			break;
		}
	}
	if (ChosenIdx == INDEX_NONE)
	{
		return INDEX_NONE;
	}

	NextVoiceIndex = (ChosenIdx + 1) % PoolCount;
	USoundWaveProcedural* Voice = VoicePool[ChosenIdx];
	const TArray<uint8>& Pcm = PcmBank[SoundIdx];
	Voice->ResetAudio();
	Voice->Duration = static_cast<float>(Pcm.Num() / 2) / static_cast<float>(AudioSampleRate);
	Voice->QueueAudio(Pcm.GetData(), Pcm.Num());
	VoiceFreeAfterTime[ChosenIdx] = Now + static_cast<double>(Voice->Duration) + VoiceReuseSafetyMarginS;
	return ChosenIdx;
}

void UCedarAudioSubsystem::Play2D(ECedarSound Sound, float Volume, float Pitch)
{
	const int32 Idx = AcquireIdleVoice(Sound);
	if (Idx == INDEX_NONE)
	{
		return;
	}
	VoiceComponents[Idx] = UGameplayStatics::SpawnSound2D(GetWorld(), VoicePool[Idx], Volume, Pitch, 0.f, nullptr, false, true);
}

void UCedarAudioSubsystem::PlayAtLocation(ECedarSound Sound, const FVector& Location, float Volume, float Pitch)
{
	const UWorld* World = GetWorld();
	if (World == nullptr)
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
	const int32 Idx = AcquireIdleVoice(Sound);
	if (Idx == INDEX_NONE)
	{
		return;
	}
	VoiceComponents[Idx] = UGameplayStatics::SpawnSoundAtLocation(
		World, VoicePool[Idx], Location, FRotator::ZeroRotator, Volume, Pitch, 0.f, ShotAttenuation, nullptr, true);
}
