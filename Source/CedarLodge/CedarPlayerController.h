#pragma once

#include "CoreMinimal.h"
#include "GameFramework/PlayerController.h"
#include "CedarPlayerController.generated.h"

/**
 * Player controller for Cedar Lodge. Drops mouse-look input for a short grace window after play starts
 * and after the app regains focus. On Mac, capturing the mouse warps the cursor to the viewport centre and
 * the warp arrives as one huge look delta, which used to pitch the camera straight up or down at startup.
 * Also clamps the camera pitch so it can never look straight up or down at the character.
 */
UCLASS()
class CEDARLODGE_API ACedarPlayerController : public APlayerController
{
	GENERATED_BODY()

public:
	ACedarPlayerController();

	virtual void AddPitchInput(float Val) override;
	virtual void AddYawInput(float Val) override;
	virtual void PlayerTick(float DeltaTime) override;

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
	void LogStartupRotation(float PrevElapsed);

	double LookGraceEndTime = 0.0;
	int32 LookGraceFramesLeft = 0;
	float PlayElapsed = 0.0f;
	float DroppedLookInput = 0.0f;
	bool bWasAppActive = true;
	bool bHasTicked = false;
};
