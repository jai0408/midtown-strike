#pragma once

#include "CoreMinimal.h"
#include "GameFramework/PlayerController.h"
#include "CedarMenuHost.h"
#include "CedarPlayerController.generated.h"

/**
 * Player controller for Cedar Lodge. Drops mouse-look input for a short grace window after play starts
 * and after the app regains focus. On Mac, capturing the mouse warps the cursor to the viewport centre and
 * the warp arrives as one huge look delta, which used to pitch the camera straight up or down at startup.
 * Also clamps the camera pitch so it can never look straight up or down at the character.
 */
UCLASS()
class CEDARLODGE_API ACedarPlayerController : public APlayerController, public ICedarMenuHost
{
	GENERATED_BODY()

public:
	ACedarPlayerController();

	virtual void AddPitchInput(float Val) override;
	virtual void AddYawInput(float Val) override;
	virtual void PlayerTick(float DeltaTime) override;

	// ICedarMenuHost (CedarPlayerMenu.cpp)
	virtual void MenuStartMatch(ECedarDifficulty Difficulty) override;
	virtual void MenuReturnToMain() override;
	virtual void MenuOpenControlsEditor() override;
	virtual void MenuApplySettings(const FCedarPlayerSettings& InSettings) override;
	virtual FCedarPlayerSettings MenuGetSettings() const override { return Settings; }
	virtual bool MenuIsMatchOver() const override;

protected:
	virtual void BeginPlay() override;
	virtual void OnPossess(APawn* InPawn) override;

	/** Seconds of ignored look input after the first rendered frame or after the app regains focus. */
	UPROPERTY(EditDefaultsOnly, Category = "Cedar|Camera")
	float LookGraceSeconds = 1.0f;

	/** Minimum frames of ignored look input, so a long loading hitch cannot use up the grace window. */
	UPROPERTY(EditDefaultsOnly, Category = "Cedar|Camera")
	int32 LookGraceFrames = 30;

	UPROPERTY(EditDefaultsOnly, Category = "Cedar|Camera")
	float MinViewPitch = -70.0f;

	UPROPERTY(EditDefaultsOnly, Category = "Cedar|Camera")
	float MaxViewPitch = 50.0f;

private:
	bool IsLookSuppressed() const;
	void StartLookGrace();
	void ApplyPitchLimits();
	/** Unhides the IsSky dome (tag MobileSkyDome) on the mobile renderer only; on desktop it would block Lumen's sky. */
	void ShowMobileSkyDome();
	/** Adds the customisable multi-touch overlay on phones (or on the Mac with -CedarTouch). */
	void CreateTouchControls();

	UPROPERTY()
	TObjectPtr<class UCedarTouchOverlay> TouchOverlay;

	// Menu flow (CedarPlayerMenu.cpp)
	void CreateMenu();
	void UpdateMenuFlow();
	void ApplySettingsToPawn() const;
	void ApplyGraphics() const;
	void SetMenuInputMode(bool bMenu);
	UPROPERTY()
	TObjectPtr<class UCedarMainMenu> Menu;
	UPROPERTY()
	TObjectPtr<class ACameraActor> MenuCamera;   // scenic view behind the menu while no soldier is possessed
	UPROPERTY()
	TObjectPtr<class ACameraActor> GripCamera;   // close-up inspection camera for -CedarGripCam shots
	FCedarPlayerSettings Settings;
	bool bEditingControls = false;
	bool bPostMatchShown = false;
	bool bTouchEnabled = false;   // phone, or -CedarTouch on the Mac
	bool bGripCam = false;
	bool bGripCamMove = false;
	bool bGripCamSetupApplied = false;
	ECedarWeapon GripWeapon = ECedarWeapon::Rifle;
	ECedarStance GripStance = ECedarStance::Standing;
	FString GripView = TEXT("3pFront");
	float GripPitch = 0.f;   // -CedarGripPitch=<deg>: aim pitch held during grip inspection
	float BaselineScreenPercentage = 100.f;
	int32 BaselineShadowRes = 2048;
	void CaptureGraphicsBaseline();
	void SetTouchOverlayShown(bool bShown);
	void InitGripCamOptions();
	void UpdateGripCam();
	/** -CedarShot=<seconds>: save a screenshot with UI at that play time, then quit (headless visual checks). */
	void UpdateTestShot();
	float TestShotAtS = 0.f;
	bool bTestShotTaken = false;
	void LogStartupRotation(float PrevElapsed);

	double LookGraceEndTime = 0.0;
	int32 LookGraceFramesLeft = 0;
	float PlayElapsed = 0.0f;
	float DroppedLookInput = 0.0f;
	bool bWasAppActive = true;
	bool bHasTicked = false;
};
