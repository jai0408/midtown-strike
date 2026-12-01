#include "CedarSoldierAnimInstance.h"

#include "Animation/AnimTypes.h"
#include "BonePose.h"
#include "TwoBoneIK.h"

namespace
{
	const FName SoldierSlot(TEXT("DefaultSlot"));

	/** A component-space bone transform sampled from one of Epic's aim-down-sights clips at t = 0. */
	struct FRefBone
	{
		FVector Pos;
		FQuat Rot;
	};

	/**
	 * Reference hold, measured from MF_Rifle_Idle_ADS / MF_Pistol_Idle_ADS (Manny component space, +Y = forward).
	 * Regenerate with an AnimPoseExtensions probe if the reference clips change.
	 */
	struct FRefHold
	{
		FRefBone UpperArmR, LowerArmR, HandR, UpperArmL, LowerArmL, HandL;
		bool bBarrelAlongHands;   // long guns: barrel = hand_r -> hand_l; pistol: barrel = body forward
	};

	const FRefHold RifleRef{
		{ FVector(-10.555, -21.433, 148.513), FQuat(-0.86322, 0.09700, -0.48965, 0.07546) },
		{ FVector(-24.512, -14.718, 125.401), FQuat(-0.39608, 0.77317, -0.20740, 0.44979) },
		{ FVector(-16.824, 7.097, 139.904), FQuat(-0.03868, 0.16909, -0.63358, 0.75398) },
		{ FVector(11.105, 7.630, 148.464), FQuat(-0.01210, 0.39036, 0.54232, 0.74388) },
		{ FVector(14.083, 29.816, 131.941), FQuat(0.26247, 0.31578, 0.89320, 0.18327) },
		{ FVector(-7.623, 43.281, 141.582), FQuat(0.45108, 0.82252, -0.31025, -0.15402) },
		true };

	const FRefHold PistolRef{
		{ FVector(-12.818, -15.353, 149.135), FQuat(0.77444, -0.48876, 0.33324, -0.22427) },
		{ FVector(-21.168, 9.869, 140.874), FQuat(0.51722, -0.75574, 0.21702, -0.33801) },
		{ FVector(-14.712, 35.218, 148.693), FQuat(-0.04546, -0.05620, 0.68281, -0.72701) },
		{ FVector(12.516, 10.894, 144.671), FQuat(0.04058, 0.49239, 0.46800, 0.73272) },
		{ FVector(14.660, 31.087, 125.651), FQuat(0.41746, 0.26191, 0.86759, 0.06647) },
		{ FVector(-2.885, 40.206, 144.477), FQuat(0.47334, 0.86328, 0.00530, -0.17512) },
		false };

	constexpr float SpineBendSplit = 0.5f;   // the chest lean is split between spine_03 and spine_05
	constexpr double ArmStretchStart = 1.0;
	constexpr double ArmMaxStretch = 1.06;   // a little give so the support hand still reaches on twisted torsos

	/** Rotation of the reference barrel frame (X = barrel, Z = up) in component space. */
	FQuat RefBarrelFrame(const FRefHold& Ref)
	{
		const FVector Barrel = Ref.bBarrelAlongHands
			? (Ref.HandL.Pos - Ref.HandR.Pos).GetSafeNormal()
			: FVector(0.0, 1.0, 0.0);
		return FRotationMatrix::MakeFromXZ(Barrel, FVector::UpVector).ToQuat();
	}

	FCompactPoseBoneIndex FindBone(const FBoneContainer& Bones, const TCHAR* Name)
	{
		const int32 MeshIndex = Bones.GetPoseBoneIndexForBoneName(FName(Name));
		return MeshIndex == INDEX_NONE ? FCompactPoseBoneIndex(INDEX_NONE) : Bones.MakeCompactPoseIndex(FMeshPoseBoneIndex(MeshIndex));
	}

	/** Solves one arm so the hand lands on Effector with HandRot, bending the elbow toward Pole. */
	void SolveArm(FCSPose<FCompactPose>& Pose, FCompactPoseBoneIndex Upper, FCompactPoseBoneIndex Lower, FCompactPoseBoneIndex Hand,
		const FVector& Effector, const FQuat& HandRot, const FVector& Pole, float Alpha)
	{
		FTransform UpperT = Pose.GetComponentSpaceTransform(Upper);
		FTransform LowerT = Pose.GetComponentSpaceTransform(Lower);
		FTransform HandT = Pose.GetComponentSpaceTransform(Hand);
		const FVector Goal = FMath::Lerp(HandT.GetLocation(), Effector, Alpha);
		const FQuat GoalRot = FQuat::Slerp(HandT.GetRotation(), HandRot, Alpha);
		AnimationCore::SolveTwoBoneIK(UpperT, LowerT, HandT, Pole, Goal, true, ArmStretchStart, ArmMaxStretch);
		HandT.SetRotation(GoalRot);
		TArray<FBoneTransform, TInlineAllocator<3>> Out;
		Out.Add(FBoneTransform(Upper, UpperT));
		Out.Add(FBoneTransform(Lower, LowerT));
		Out.Add(FBoneTransform(Hand, HandT));
		Pose.SafeSetCSBoneTransforms(Out);
	}
}

FAnimInstanceProxy* UCedarSoldierAnimInstance::CreateAnimInstanceProxy()
{
	return new FCedarSoldierAnimProxy(this);
}

void UCedarSoldierAnimInstance::DestroyAnimInstanceProxy(FAnimInstanceProxy* InProxy)
{
	delete InProxy;
}

void FCedarSoldierAnimProxy::Initialize(UAnimInstance* InAnimInstance)
{
	FAnimInstanceProxy::Initialize(InAnimInstance);   // resets the slot trackers
	RegisterSlotNodeWithAnimInstance(SoldierSlot);
}

void FCedarSoldierAnimProxy::PreUpdate(UAnimInstance* InAnimInstance, float DeltaSeconds)
{
	FAnimInstanceProxy::PreUpdate(InAnimInstance, DeltaSeconds);
	if (const UCedarSoldierAnimInstance* Soldier = Cast<UCedarSoldierAnimInstance>(InAnimInstance))
	{
		Hold = Soldier->PendingHold;   // game thread -> worker thread copy
	}
}

void FCedarSoldierAnimProxy::Update(float DeltaSeconds)
{
	// Same bookkeeping as FAnimNode_Slot::Update_AnyThread so montages on DefaultSlot get their weight.
	GetSlotWeight(SoldierSlot, SlotWeight, SourceWeight, TotalNodeWeight);
	UpdateSlotNodeWeight(SoldierSlot, SlotWeight, 1.f);
}

void FCedarSoldierAnimProxy::CacheBones()
{
	FAnimInstanceProxy::CacheBones();
	ResolveBones();
}

void FCedarSoldierAnimProxy::ResolveBones()
{
	const FBoneContainer& Bones = GetRequiredBones();
	Spine03 = FindBone(Bones, TEXT("spine_03"));
	Spine05 = FindBone(Bones, TEXT("spine_05"));
	UpperArmR = FindBone(Bones, TEXT("upperarm_r"));
	LowerArmR = FindBone(Bones, TEXT("lowerarm_r"));
	HandR = FindBone(Bones, TEXT("hand_r"));
	UpperArmL = FindBone(Bones, TEXT("upperarm_l"));
	LowerArmL = FindBone(Bones, TEXT("lowerarm_l"));
	HandL = FindBone(Bones, TEXT("hand_l"));
}

bool FCedarSoldierAnimProxy::Evaluate(FPoseContext& Output)
{
	EvaluateSlot(Output);
	if (!HandL.IsValid())
	{
		ResolveBones();   // CacheBones is not guaranteed for an instance without an anim graph
	}
	if (Hold.Style != ECedarHoldStyle::None && Hold.Alpha > KINDA_SMALL_NUMBER)
	{
		ApplyHold(Output);
	}
	return true;
}

void FCedarSoldierAnimProxy::EvaluateSlot(FPoseContext& Output)
{
	Output.ResetToRefPose();
	if (SlotWeight <= ZERO_ANIMWEIGHT_THRESH)
	{
		return;
	}
	FPoseContext Source(Output);
	Source.ResetToRefPose();
	const FAnimationPoseData SourceData(Source);
	FAnimationPoseData OutputData(Output);
	SlotEvaluatePose(SoldierSlot, SourceData, SourceWeight, OutputData, SlotWeight, TotalNodeWeight);
}

void FCedarSoldierAnimProxy::ApplyHold(FPoseContext& Output) const
{
	const FCompactPoseBoneIndex Needed[] = { UpperArmR, LowerArmR, HandR, UpperArmL, LowerArmL, HandL };
	for (const FCompactPoseBoneIndex& Index : Needed)
	{
		if (!Index.IsValid() || !Output.Pose.IsValidIndex(Index))
		{
			return;   // bones stripped (LOD) or not cached yet: keep the clip's arms
		}
	}

	const FRefHold& Ref = (Hold.Style == ECedarHoldStyle::Pistol) ? PistolRef : RifleRef;
	const FQuat AimCS = GetComponentTransform().GetRotation().Inverse() * Hold.AimWorld;
	// Rotates anything measured in the reference pose into the current aim.
	const FQuat Delta = AimCS * RefBarrelFrame(Ref).Inverse();

	FCSPose<FCompactPose> Pose;
	Pose.InitPose(Output.Pose);

	// Lean the chest with the aim pitch (like an aim offset): the shoulders then keep the same relation to the
	// view, so looking down never swings the upper arms into a first-person camera and 3P aiming looks natural.
	const FVector AimFwd = AimCS.GetForwardVector();
	const FVector LevelFwd = FVector(AimFwd.X, AimFwd.Y, 0.0).GetSafeNormal();
	if (Hold.SpineBendShare > 0.f && !LevelFwd.IsNearlyZero() && Spine03.IsValid() && Spine05.IsValid()
		&& Output.Pose.IsValidIndex(Spine03) && Output.Pose.IsValidIndex(Spine05))
	{
		const FQuat FullBend = FQuat::FindBetweenNormals(LevelFwd, AimFwd);
		const FQuat StepBend = FQuat::Slerp(FQuat::Identity, FullBend, Hold.SpineBendShare * SpineBendSplit * Hold.Alpha);
		for (const FCompactPoseBoneIndex& Spine : { Spine03, Spine05 })
		{
			FTransform T = Pose.GetComponentSpaceTransform(Spine);
			T.SetRotation(StepBend * T.GetRotation());
			const FBoneTransform Bent[] = { FBoneTransform(Spine, T) };
			Pose.SafeSetCSBoneTransforms(Bent);
		}
	}

	// Right hand: same place relative to the right shoulder as in the reference, swung to the aim.
	const FVector ShoulderR = Pose.GetComponentSpaceTransform(UpperArmR).GetLocation();
	const FVector HandRGoal = Hold.bRightHandWorld
		? GetComponentTransform().InverseTransformPosition(Hold.RightHandWorld)
		: ShoulderR + Delta.RotateVector(Ref.HandR.Pos - Ref.UpperArmR.Pos);
	const FVector ElbowRPole = ShoulderR + Delta.RotateVector(Ref.LowerArmR.Pos - Ref.UpperArmR.Pos);
	SolveArm(Pose, UpperArmR, LowerArmR, HandR, HandRGoal, Delta * Ref.HandR.Rot, ElbowRPole, Hold.Alpha);

	// Left hand: offset from the right hand as in the reference; long guns slide it along the barrel to the foregrip.
	FVector RefLeftFromRight = Ref.HandL.Pos - Ref.HandR.Pos;
	if (Ref.bBarrelAlongHands && Hold.ForegripCm > 0.f)
	{
		RefLeftFromRight = RefLeftFromRight.GetSafeNormal() * Hold.ForegripCm;
	}
	const FVector ShoulderL = Pose.GetComponentSpaceTransform(UpperArmL).GetLocation();
	const FVector HandLGoal = HandRGoal + Delta.RotateVector(RefLeftFromRight);
	const FVector ElbowLPole = ShoulderL + Delta.RotateVector(Ref.LowerArmL.Pos - Ref.UpperArmL.Pos);
	SolveArm(Pose, UpperArmL, LowerArmL, HandL, HandLGoal, Delta * Ref.HandL.Rot, ElbowLPole, Hold.Alpha);

	FCSPose<FCompactPose>::ConvertComponentPosesToLocalPoses(MoveTemp(Pose), Output.Pose);
}
