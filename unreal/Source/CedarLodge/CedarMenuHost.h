#pragma once

#include "CoreMinimal.h"
#include "UObject/Interface.h"
#include "CedarTypes.h"
#include "CedarMenuHost.generated.h"

/** Graphics presets offered in the settings screen (mapped to render scale / shadow quality by the controller). */
UENUM(BlueprintType)
enum class ECedarGraphicsQuality : uint8
{
	Low,
	Medium,
	High
};

/** Player settings the menu edits. Persisted by UCedarSettingsSave; applied by the player controller. */
USTRUCT(BlueprintType)
struct FCedarPlayerSettings
{
	GENERATED_BODY()

	/** Touch/mouse look speed, degrees per 100 px. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite)
	float LookSensitivity = 9.f;
	/** 0 = off, 1 = full aim assist. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite)
	float AimAssist = 1.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite)
	ECedarGraphicsQuality Graphics = ECedarGraphicsQuality::High;
	UPROPERTY(EditAnywhere, BlueprintReadWrite)
	ECedarDifficulty Difficulty = ECedarDifficulty::Normal;
};

/** What the menu widget calls. Implemented by ACedarPlayerController; the menu never touches gameplay directly. */
UINTERFACE(MinimalAPI)
class UCedarMenuHost : public UInterface
{
	GENERATED_BODY()
};

class ICedarMenuHost
{
	GENERATED_BODY()

public:
	/** Starts (or restarts) a 5v5 match at the given difficulty and hides the menu. */
	virtual void MenuStartMatch(ECedarDifficulty Difficulty) = 0;
	/** Leaves a finished or running match and shows the main menu again. */
	virtual void MenuReturnToMain() = 0;
	/** Opens the touch-layout editor (drag controls anywhere); the menu hides until the editor is closed. */
	virtual void MenuOpenControlsEditor() = 0;
	/** Applies and persists settings immediately (sensitivity, aim assist, graphics, last difficulty). */
	virtual void MenuApplySettings(const FCedarPlayerSettings& Settings) = 0;
	virtual FCedarPlayerSettings MenuGetSettings() const = 0;
	/** True once the current match has ended (the menu shows PLAY AGAIN / MENU over the scoreboard). */
	virtual bool MenuIsMatchOver() const = 0;
};
