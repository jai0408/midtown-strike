#include "CedarPlayerController.h"

#include "Camera/PlayerCameraManager.h"
#include "Engine/World.h"
#include "Framework/Application/SlateApplication.h"

DEFINE_LOG_CATEGORY_STATIC(LogCedarCamera, Log, All);

namespace
{
	/** Play times (seconds) at which the control rotation is logged, for verifying the startup view. */
	constexpr float StartupLogTimes[] = { 0.5f, 2.0f, 5.0f, 12.0f };

	bool IsAppActive()
	{
		return !FSlateApplication::IsInitialized() || FSlateApplication::Get().IsActive();
	}
}

ACedarPlayerController::ACedarPlayerController()
{
	PrimaryActorTick.bCanEverTick = true;
}

void ACedarPlayerController::BeginPlay()
{
	Super::BeginPlay();
	bWasAppActive = IsAppActive();
	StartLookGrace();
	ApplyPitchLimits();
}

void ACedarPlayerController::OnPossess(APawn* InPawn)
{
	Super::OnPossess(InPawn);
	StartLookGrace();
	ApplyPitchLimits();
}

void ACedarPlayerController::PlayerTick(float DeltaTime)
{
	// Restart the grace window before Super::PlayerTick, which processes this frame's input: a cursor warp on
	// the first frame or on the frame the app regains focus must already be suppressed.
	const bool bAppActive = IsAppActive();
	if (!bHasTicked || (bAppActive && !bWasAppActive))
	{
		StartLookGrace();
	}
	bHasTicked = true;
	bWasAppActive = bAppActive;

	Super::PlayerTick(DeltaTime);

	if (LookGraceFramesLeft > 0)
	{
		--LookGraceFramesLeft;
	}

	const float PrevElapsed = PlayElapsed;
	PlayElapsed += DeltaTime;
	LogStartupRotation(PrevElapsed);
}

void ACedarPlayerController::AddPitchInput(float Val)
{
	if (IsLookSuppressed())
	{
		DroppedLookInput += FMath::Abs(Val);
		return;
	}
	Super::AddPitchInput(Val);
}

void ACedarPlayerController::AddYawInput(float Val)
{
	if (IsLookSuppressed())
	{
		DroppedLookInput += FMath::Abs(Val);
		return;
	}
	Super::AddYawInput(Val);
}

bool ACedarPlayerController::IsLookSuppressed() const
{
	if (LookGraceFramesLeft > 0)
	{
		return true;
	}
	const UWorld* World = GetWorld();
	return World != nullptr && World->GetRealTimeSeconds() < LookGraceEndTime;
}

void ACedarPlayerController::StartLookGrace()
{
	LookGraceFramesLeft = LookGraceFrames;
	if (const UWorld* World = GetWorld())
	{
		LookGraceEndTime = World->GetRealTimeSeconds() + LookGraceSeconds;
	}
}

void ACedarPlayerController::ApplyPitchLimits()
{
	if (PlayerCameraManager == nullptr)
	{
		return;
	}
	PlayerCameraManager->ViewPitchMin = MinViewPitch;
	PlayerCameraManager->ViewPitchMax = MaxViewPitch;
}

void ACedarPlayerController::LogStartupRotation(float PrevElapsed)
{
	for (const float LogTime : StartupLogTimes)
	{
		if (PrevElapsed < LogTime && PlayElapsed >= LogTime)
		{
			const FRotator Rot = GetControlRotation().GetNormalized();
			UE_LOG(LogCedarCamera, Log, TEXT("CEDAR_CAMERA t=%.1f pitch=%.1f yaw=%.1f suppressed=%d dropped_look=%.1f"),
				PlayElapsed, Rot.Pitch, Rot.Yaw, IsLookSuppressed() ? 1 : 0, DroppedLookInput);
		}
	}
}
