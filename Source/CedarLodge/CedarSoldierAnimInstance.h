#pragma once

#include "CoreMinimal.h"
#include "Animation/AnimInstance.h"
#include "Animation/AnimInstanceProxy.h"
#include "CedarSoldierAnimInstance.generated.h"

/** Which reference hold the arms use (from Epic's aim-down-sights poses). */
enum class ECedarHoldStyle : uint8
{
	None,     // knife or no weapon: the clip's own arms
	LongGun,  // rifle / sniper: right hand on the grip, left hand along the barrel
	Pistol    // both hands clasped on the grip
};

/** Game-thread request for the two-hand hold; copied into the proxy every update. */
struct FCedarHoldRequest
{
	ECedarHoldStyle Style = ECedarHoldStyle::None;
	FQuat AimWorld = FQuat::Identity;   // where the weapon should point (world space)
	float ForegripCm = 0.f;             // grip-to-left-hand distance along the barrel (long guns)
	bool bRightHandWorld = false;       // first person: the right hand goes to RightHandWorld instead of the shoulder hold
	FVector RightHandWorld = FVector::ZeroVector;
	float Alpha = 0.f;                  // 0 = clip's own arms, 1 = full hold
	float SpineBendShare = 0.f;         // share of the aim pitch the chest leans with (keeps shoulders under the view)
};

/** Plays the soldier's montage slot (like Epic's Slot node) and then bends both arms onto the weapon. */
struct FCedarSoldierAnimProxy : public FAnimInstanceProxy
{
	FCedarSoldierAnimProxy() = default;
	explicit FCedarSoldierAnimProxy(UAnimInstance* InInstance) : FAnimInstanceProxy(InInstance) {}

	virtual void Initialize(UAnimInstance* InAnimInstance) override;
	virtual void PreUpdate(UAnimInstance* InAnimInstance, float DeltaSeconds) override;
	virtual void Update(float DeltaSeconds) override;
	virtual void CacheBones() override;
	virtual bool Evaluate(FPoseContext& Output) override;

private:
	void ResolveBones();
	void EvaluateSlot(FPoseContext& Output);
	void ApplyHold(FPoseContext& Output) const;

	FCedarHoldRequest Hold;
	float SlotWeight = 0.f;
	float SourceWeight = 1.f;
	float TotalNodeWeight = 0.f;

	// Compact pose indices, refreshed whenever the required bones change.
	FCompactPoseBoneIndex Spine03 = FCompactPoseBoneIndex(INDEX_NONE);
	FCompactPoseBoneIndex Spine05 = FCompactPoseBoneIndex(INDEX_NONE);
	FCompactPoseBoneIndex UpperArmR = FCompactPoseBoneIndex(INDEX_NONE);
	FCompactPoseBoneIndex LowerArmR = FCompactPoseBoneIndex(INDEX_NONE);
	FCompactPoseBoneIndex HandR = FCompactPoseBoneIndex(INDEX_NONE);
	FCompactPoseBoneIndex UpperArmL = FCompactPoseBoneIndex(INDEX_NONE);
	FCompactPoseBoneIndex LowerArmL = FCompactPoseBoneIndex(INDEX_NONE);
	FCompactPoseBoneIndex HandL = FCompactPoseBoneIndex(INDEX_NONE);
};

/**
 * Native replacement for ABP_Unarmed: the soldier's clips play through "DefaultSlot" montages and the arms are
 * then solved with two-bone IK into a weapon hold rotated to the aim, so every clip (run, crouch, prone) holds the
 * gun the same way and the left hand reaches as far along the barrel as the weapon is long.
 */
UCLASS(Transient, NotBlueprintable)
class CEDARLODGE_API UCedarSoldierAnimInstance : public UAnimInstance
{
	GENERATED_BODY()

public:
	void SetHold(const FCedarHoldRequest& InHold) { PendingHold = InHold; }

protected:
	virtual FAnimInstanceProxy* CreateAnimInstanceProxy() override;
	virtual void DestroyAnimInstanceProxy(FAnimInstanceProxy* InProxy) override;

private:
	friend struct FCedarSoldierAnimProxy;
	FCedarHoldRequest PendingHold;
};
