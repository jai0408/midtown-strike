#include "CedarSettingsSave.h"

#include "Kismet/GameplayStatics.h"

namespace
{
	bool IsValidGraphicsQuality(ECedarGraphicsQuality Quality)
	{
		switch (Quality)
		{
		case ECedarGraphicsQuality::Low:
		case ECedarGraphicsQuality::Medium:
		case ECedarGraphicsQuality::High:
			return true;
		default:
			return false;
		}
	}

	bool IsValidDifficulty(ECedarDifficulty Difficulty)
	{
		switch (Difficulty)
		{
		case ECedarDifficulty::Easy:
		case ECedarDifficulty::Normal:
		case ECedarDifficulty::Hard:
		case ECedarDifficulty::VeryHard:
			return true;
		default:
			return false;
		}
	}
}

FCedarPlayerSettings UCedarSettingsSave::Sanitize(const FCedarPlayerSettings& InSettings)
{
	const FCedarPlayerSettings Defaults;
	FCedarPlayerSettings Clamped = InSettings;

	// Guard against NaN/Inf or hand-edited out-of-range values that would break look or aim assist math.
	Clamped.LookSensitivity = FMath::IsFinite(Clamped.LookSensitivity)
		? FMath::Clamp(Clamped.LookSensitivity, MinSensitivity, MaxSensitivity)
		: Defaults.LookSensitivity;

	Clamped.AimAssist = FMath::IsFinite(Clamped.AimAssist)
		? FMath::Clamp(Clamped.AimAssist, MinAimAssist, MaxAimAssist)
		: Defaults.AimAssist;

	if (!IsValidGraphicsQuality(Clamped.Graphics))
	{
		Clamped.Graphics = Defaults.Graphics;
	}
	if (!IsValidDifficulty(Clamped.Difficulty))
	{
		Clamped.Difficulty = Defaults.Difficulty;
	}
	return Clamped;
}

FCedarPlayerSettings UCedarSettingsSave::LoadOrDefault()
{
	const FString Slot(SlotName);
	if (!UGameplayStatics::DoesSaveGameExist(Slot, UserIndex))
	{
		return FCedarPlayerSettings();
	}
	const UCedarSettingsSave* Loaded = Cast<UCedarSettingsSave>(UGameplayStatics::LoadGameFromSlot(Slot, UserIndex));
	if (Loaded == nullptr || Loaded->Version != CurrentVersion)
	{
		return FCedarPlayerSettings();
	}
	return Sanitize(Loaded->Settings);
}

void UCedarSettingsSave::Save(const FCedarPlayerSettings& InSettings)
{
	UCedarSettingsSave* SaveObject = Cast<UCedarSettingsSave>(UGameplayStatics::CreateSaveGameObject(StaticClass()));
	if (SaveObject == nullptr)
	{
		return;
	}
	SaveObject->Version = CurrentVersion;
	SaveObject->Settings = Sanitize(InSettings);
	UGameplayStatics::SaveGameToSlot(SaveObject, FString(SlotName), UserIndex);
}
