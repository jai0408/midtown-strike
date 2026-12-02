#pragma once

#include "CoreMinimal.h"
#include "CedarMenuHost.h"
#include "GameFramework/SaveGame.h"
#include "CedarSettingsSave.generated.h"

/** Persistent player settings edited by UCedarMainMenu and applied by ACedarPlayerController. */
UCLASS()
class CEDARLODGE_API UCedarSettingsSave : public USaveGame
{
	GENERATED_BODY()

public:
	static constexpr int32 CurrentVersion = 1;
	static constexpr int32 UserIndex = 0;
	static constexpr const TCHAR* SlotName = TEXT("CedarSettings");

	// Shared clamping bounds used both on load and by the settings menu sliders.
	static constexpr float MinSensitivity = 2.f;
	static constexpr float MaxSensitivity = 30.f;
	static constexpr float MinAimAssist = 0.f;
	static constexpr float MaxAimAssist = 1.f;

	UPROPERTY()
	FCedarPlayerSettings Settings;

	/** Schema version so incompatible saves safely fall back to defaults. */
	UPROPERTY()
	int32 Version = CurrentVersion;

	/** Clamps numeric ranges and validates enum values against defaults. */
	static FCedarPlayerSettings Sanitize(const FCedarPlayerSettings& InSettings);

	/** Loads saved settings from SlotName/UserIndex, clamping values or returning defaults if missing/invalid. */
	static FCedarPlayerSettings LoadOrDefault();

	/** Persists sanitized settings to SlotName/UserIndex. */
	static void Save(const FCedarPlayerSettings& InSettings);
};
