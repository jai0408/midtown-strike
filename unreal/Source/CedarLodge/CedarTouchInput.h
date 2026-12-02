#pragma once

#include "CoreMinimal.h"
#include "UObject/Interface.h"
#include "CedarTouchInput.generated.h"

/** Every on-screen touch control. The layout editor stores one FCedarTouchControlLayout per id. */
UENUM(BlueprintType)
enum class ECedarTouchControl : uint8
{
	MoveStick,
	LookPad,
	Fire,
	Aim,
	Crouch,
	Jump,
	Reload,
	SwapWeapon,
	Knife,
	ToggleView,
	Prone,
	Count UMETA(Hidden)
};

/** What the touch overlay drives. Implemented by ACedarCharacter; the overlay never touches gameplay directly. */
UINTERFACE(MinimalAPI)
class UCedarTouchInput : public UInterface
{
	GENERATED_BODY()
};

class ICedarTouchInput
{
	GENERATED_BODY()

public:
	/** Move stick, -1..1 on each axis (X = right, Y = forward). Called every frame while held, zero on release. */
	virtual void TouchMove(const FVector2D& Axis) = 0;
	/** Look drag in screen pixels since the last call; the receiver applies sensitivity and aim assist. */
	virtual void TouchLook(const FVector2D& DeltaPixels) = 0;
	virtual void TouchFire(bool bPressed) = 0;
	virtual void TouchAim(bool bPressed) = 0;
	virtual void TouchCrouch() = 0;
	virtual void TouchProne() = 0;
	virtual void TouchJump() = 0;
	virtual void TouchReload() = 0;
	virtual void TouchSwapWeapon() = 0;
	virtual void TouchKnife() = 0;
	virtual void TouchToggleView() = 0;
	virtual bool IsTouchAiming() const { return false; }
	virtual bool IsTouchCrouching() const { return false; }
	virtual bool IsTouchProning() const { return false; }
};
