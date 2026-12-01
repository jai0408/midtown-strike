#include "CedarTouchOverlay.h"

#include "Fonts/FontMeasure.h"
#include "Fonts/SlateFontInfo.h"
#include "Framework/Application/SlateApplication.h"
#include "GameFramework/Pawn.h"
#include "InputCoreTypes.h"
#include "Rendering/DrawElements.h"
#include "Rendering/SlateLayoutTransform.h"
#include "Rendering/SlateRenderer.h"
#include "Styling/CoreStyle.h"
#include "Styling/SlateBrush.h"

namespace
{
	constexpr int32 MousePointerIndex = 0;

	// LookPad width scales with SizeNorm so the default SizeNorm (0.90) spans ~55% of viewport width on any aspect ratio.
	constexpr float LookPadWidthPerSizeNorm = 0.55f / 0.90f;
	constexpr float MoveZoneRadiusMultiplier = 2.0f;
	constexpr float MoveKnobSizeRatio = 0.44f;
	constexpr double MoveStickDeadzone = 0.08;

	// Edit mode sizing clamps and toolbar geometry (expressed relative to viewport height).
	constexpr float MinButtonSizeNorm = 0.06f;
	constexpr float MaxButtonSizeNorm = 0.35f;
	constexpr float MinLookPadSizeNorm = 0.25f;
	constexpr float MaxLookPadSizeNorm = 1.0f;
	constexpr float EditPinchMarginPx = 28.f;
	constexpr double MinPinchDistancePx = 12.0;

	constexpr float EditToolbarCenterYNorm = 0.115f;
	constexpr float EditButtonHeightNorm = 0.065f;
	constexpr float EditButtonAspect = 2.2f;
	constexpr float EditButtonGapRatio = 0.35f;

	// Brush outline & typography tuning.
	constexpr float DefaultOutlineWidth = 2.5f;
	constexpr float HighlightOutlineWidth = 4.0f;
	constexpr float KnobOutlineWidth = 1.5f;
	constexpr float LookPadOutlineWidth = 1.5f;
	constexpr float LookPadCornerRadius = 12.f;
	constexpr float ToolbarCornerRadius = 10.f;

	constexpr float MinFontSize = 9.f;
	constexpr float MaxFontSize = 26.f;
	constexpr float ButtonFontRatio = 0.16f;
	constexpr float ButtonLabelMaxWidthRatio = 0.80f;
	constexpr float ToolbarFontRatio = 0.36f;
	constexpr float ToolbarLabelMaxWidthRatio = 0.85f;
	constexpr float LookEditLabelFontRatio = 0.045f;
	constexpr float FallbackControlOpacity = 0.75f;
	constexpr float MinButtonLabelAlpha = 0.65f;
	constexpr float MinLabelFitWidthPx = 1.f;
	constexpr double FallbackFontHeightRatio = 1.35;
	constexpr double FallbackCharAspect = 0.60;

	struct FColorSpec
	{
		float R;
		float G;
		float B;
		float A;

		FLinearColor ToLinear(float AlphaScale = 1.f) const
		{
			return FLinearColor(R, G, B, FMath::Clamp(A * AlphaScale, 0.f, 1.f));
		}
	};

	constexpr FColorSpec OutlineDefault{ 1.0f, 1.0f, 1.0f, 0.85f };
	constexpr FColorSpec OutlineHighlight{ 1.0f, 0.80f, 0.15f, 0.98f };
	constexpr FColorSpec OutlineKnob{ 1.0f, 1.0f, 1.0f, 0.90f };
	constexpr FColorSpec OutlineLookPad{ 1.0f, 1.0f, 1.0f, 0.16f };

	constexpr FColorSpec FillButtonNormal{ 0.05f, 0.07f, 0.10f, 0.54f };
	constexpr FColorSpec FillButtonPressed{ 0.22f, 0.48f, 0.72f, 0.78f };
	constexpr FColorSpec FillFireNormal{ 0.18f, 0.05f, 0.05f, 0.58f };
	constexpr FColorSpec FillFirePressed{ 0.82f, 0.22f, 0.16f, 0.85f };
	constexpr FColorSpec FillStickBase{ 0.05f, 0.07f, 0.10f, 0.42f };
	constexpr FColorSpec FillStickKnob{ 0.88f, 0.92f, 0.98f, 0.78f };
	constexpr FColorSpec FillLookGameplay{ 0.04f, 0.06f, 0.09f, 0.20f };
	constexpr FColorSpec FillLookEdit{ 0.08f, 0.16f, 0.24f, 0.34f };
	constexpr FColorSpec FillSelectedTint{ 0.22f, 0.18f, 0.05f, 0.65f };
	constexpr FColorSpec FillDoneButton{ 0.10f, 0.42f, 0.20f, 0.88f };
	constexpr FColorSpec FillResetButton{ 0.48f, 0.14f, 0.12f, 0.88f };
	constexpr FColorSpec LabelColorSpec{ 1.0f, 1.0f, 1.0f, 0.95f };
	constexpr FColorSpec EditLabelColorSpec{ 1.0f, 1.0f, 1.0f, 0.90f };

	constexpr ECedarTouchControl ActionButtons[] = {
		ECedarTouchControl::Fire,
		ECedarTouchControl::Aim,
		ECedarTouchControl::Crouch,
		ECedarTouchControl::Prone,
		ECedarTouchControl::Jump,
		ECedarTouchControl::Reload,
		ECedarTouchControl::SwapWeapon,
		ECedarTouchControl::Knife,
		ECedarTouchControl::ToggleView
	};

	const TCHAR* GetControlLabel(ECedarTouchControl Control)
	{
		switch (Control)
		{
		case ECedarTouchControl::MoveStick:  return TEXT("MOVE");
		case ECedarTouchControl::LookPad:    return TEXT("LOOK");
		case ECedarTouchControl::Fire:       return TEXT("FIRE");
		case ECedarTouchControl::Aim:        return TEXT("AIM");
		case ECedarTouchControl::Crouch:     return TEXT("CROUCH");
		case ECedarTouchControl::Prone:      return TEXT("PRONE");
		case ECedarTouchControl::Jump:       return TEXT("JUMP");
		case ECedarTouchControl::Reload:     return TEXT("RELOAD");
		case ECedarTouchControl::SwapWeapon: return TEXT("SWAP");
		case ECedarTouchControl::Knife:      return TEXT("KNIFE");
		case ECedarTouchControl::ToggleView: return TEXT("VIEW");
		default:                             return TEXT("");
		}
	}

	bool IsValidLocalSize(const FVector2D& Size)
	{
		return Size.X > KINDA_SMALL_NUMBER && Size.Y > KINDA_SMALL_NUMBER;
	}

	bool IsPointInRect(const FVector2D& Point, const FVector2D& TopLeft, const FVector2D& Size)
	{
		return Point.X >= TopLeft.X && Point.X <= TopLeft.X + Size.X
			&& Point.Y >= TopLeft.Y && Point.Y <= TopLeft.Y + Size.Y;
	}

	FVector2D MeasureSlateText(const FString& Text, const FSlateFontInfo& FontInfo)
	{
		if (FSlateApplication::IsInitialized())
		{
			if (FSlateRenderer* Renderer = FSlateApplication::Get().GetRenderer())
			{
				return Renderer->GetFontMeasureService()->Measure(Text, FontInfo);
			}
		}
		const double EstHeight = static_cast<double>(FontInfo.Size) * FallbackFontHeightRatio;
		return FVector2D(EstHeight * FallbackCharAspect * static_cast<double>(Text.Len()), EstHeight);
	}
}

UCedarTouchOverlay::UCedarTouchOverlay(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
	, Controls(UCedarTouchLayoutSave::MakeDefaultLayout())
	, CircleBrush(FLinearColor::White, 0.f, OutlineDefault.ToLinear(), DefaultOutlineWidth)
	, CircleHighlightBrush(FLinearColor::White, 0.f, OutlineHighlight.ToLinear(), HighlightOutlineWidth)
	, KnobBrush(FLinearColor::White, 0.f, OutlineKnob.ToLinear(), KnobOutlineWidth)
	, LookPadBrush(FLinearColor::White, LookPadCornerRadius, OutlineLookPad.ToLinear(), LookPadOutlineWidth)
	, RoundedRectBrush(FLinearColor::White, ToolbarCornerRadius, OutlineDefault.ToLinear(), DefaultOutlineWidth)
	, RoundedRectHighlightBrush(FLinearColor::White, ToolbarCornerRadius, OutlineHighlight.ToLinear(), HighlightOutlineWidth)
{
	// HalfHeightRadius turns any square rounded-box brush into a crisp resolution-independent circle.
	CircleBrush.OutlineSettings.RoundingType = ESlateBrushRoundingType::HalfHeightRadius;
	CircleHighlightBrush.OutlineSettings.RoundingType = ESlateBrushRoundingType::HalfHeightRadius;
	KnobBrush.OutlineSettings.RoundingType = ESlateBrushRoundingType::HalfHeightRadius;
}

void UCedarTouchOverlay::NativeConstruct()
{
	Super::NativeConstruct();
	// UUserWidget defaults to SelfHitTestInvisible, which would ignore touch/mouse events on an asset-free widget.
	SetVisibility(ESlateVisibility::Visible);
	Controls = UCedarTouchLayoutSave::LoadOrDefault();
}

void UCedarTouchOverlay::NativeDestruct()
{
	ReleaseAllGameplayInputs();
	ClearEditPointers();
	bMousePointerActive = false;
	Super::NativeDestruct();
}

void UCedarTouchOverlay::SetEditMode(bool bEnable)
{
	if (bEditMode == bEnable)
	{
		return;
	}
	ReleaseAllGameplayInputs();
	ClearEditPointers();
	SelectedControl.Reset();
	bMousePointerActive = false;
	bEditMode = bEnable;
}

void UCedarTouchOverlay::SaveLayout()
{
	UCedarTouchLayoutSave::SaveControls(Controls);
}

void UCedarTouchOverlay::ResetLayout()
{
	ClearEditPointers();
	SelectedControl.Reset();
	Controls = UCedarTouchLayoutSave::MakeDefaultLayout();
	SaveLayout();
}

void UCedarTouchOverlay::NativeTick(const FGeometry& MyGeometry, float InDeltaTime)
{
	Super::NativeTick(MyGeometry, InDeltaTime);
	if (!bEditMode && bMoveStickActive)
	{
		if (ICedarTouchInput* Input = GetTouchInput())
		{
			Input->TouchMove(MoveStickAxis);
		}
	}
}

int32 UCedarTouchOverlay::NativePaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry,
	const FSlateRect& MyCullingRect, FSlateWindowElementList& OutDrawElements, int32 LayerId,
	const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	int32 Layer = Super::NativePaint(Args, AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle, bParentEnabled);
	if (!IsValidLocalSize(AllottedGeometry.GetLocalSize()))
	{
		return Layer;
	}

	// Draw LookPad beneath everything else so right-hand buttons remain clearly visible over it.
	Layer = DrawLookPad(AllottedGeometry, OutDrawElements, Layer);

	const bool bMoveStickSelected = bEditMode && SelectedControl.IsSet()
		&& SelectedControl.GetValue() == ECedarTouchControl::MoveStick;
	if (!bMoveStickSelected)
	{
		Layer = DrawMoveStick(AllottedGeometry, OutDrawElements, Layer);
	}

	// Draw unselected buttons first, then the selected edit control on top so its highlight is never occluded.
	for (const ECedarTouchControl Control : ActionButtons)
	{
		if (!bEditMode || !SelectedControl.IsSet() || SelectedControl.GetValue() != Control)
		{
			Layer = DrawActionButton(Control, AllottedGeometry, OutDrawElements, Layer);
		}
	}
	if (bMoveStickSelected)
	{
		Layer = DrawMoveStick(AllottedGeometry, OutDrawElements, Layer);
	}
	else if (bEditMode && SelectedControl.IsSet() && SelectedControl.GetValue() != ECedarTouchControl::LookPad)
	{
		Layer = DrawActionButton(SelectedControl.GetValue(), AllottedGeometry, OutDrawElements, Layer);
	}
	if (bEditMode)
	{
		Layer = DrawEditToolbar(AllottedGeometry, OutDrawElements, Layer);
	}
	return Layer;
}

FReply UCedarTouchOverlay::NativeOnTouchStarted(const FGeometry& InGeometry, const FPointerEvent& InGestureEvent)
{
	const int32 PointerIndex = static_cast<int32>(InGestureEvent.GetPointerIndex());
	const FVector2D LocalPos = InGeometry.AbsoluteToLocal(InGestureEvent.GetScreenSpacePosition());
	if (HandlePointerDown(PointerIndex, LocalPos, InGeometry.GetLocalSize()))
	{
		// Capture this finger index so dragging outside the viewport never drops TouchEnded.
		return FReply::Handled().CaptureMouse(TakeWidget());
	}
	return FReply::Handled();
}

FReply UCedarTouchOverlay::NativeOnTouchMoved(const FGeometry& InGeometry, const FPointerEvent& InGestureEvent)
{
	const int32 PointerIndex = static_cast<int32>(InGestureEvent.GetPointerIndex());
	const FVector2D LocalPos = InGeometry.AbsoluteToLocal(InGestureEvent.GetScreenSpacePosition());
	HandlePointerMove(PointerIndex, LocalPos, InGeometry.GetLocalSize());
	return FReply::Handled();
}

FReply UCedarTouchOverlay::NativeOnTouchEnded(const FGeometry& InGeometry, const FPointerEvent& InGestureEvent)
{
	const int32 PointerIndex = static_cast<int32>(InGestureEvent.GetPointerIndex());
	const bool bWasTracked = ActivePointers.Contains(PointerIndex) || PointerPositions.Contains(PointerIndex);
	HandlePointerUp(PointerIndex, InGeometry.GetLocalSize());
	return bWasTracked ? FReply::Handled().ReleaseMouseCapture() : FReply::Handled();
}

FReply UCedarTouchOverlay::NativeOnMouseButtonDown(const FGeometry& InGeometry, const FPointerEvent& InMouseEvent)
{
	// Ignore touch-synthesized mouse events so real touchscreens never double-trigger pointer 0.
	if (InMouseEvent.IsTouchEvent() || InMouseEvent.GetEffectingButton() != EKeys::LeftMouseButton)
	{
		return FReply::Unhandled();
	}
	const FVector2D LocalPos = InGeometry.AbsoluteToLocal(InMouseEvent.GetScreenSpacePosition());
	if (HandlePointerDown(MousePointerIndex, LocalPos, InGeometry.GetLocalSize()))
	{
		bMousePointerActive = true;
		return FReply::Handled().CaptureMouse(TakeWidget());
	}
	return FReply::Handled();
}

FReply UCedarTouchOverlay::NativeOnMouseMove(const FGeometry& InGeometry, const FPointerEvent& InMouseEvent)
{
	if (InMouseEvent.IsTouchEvent() || !bMousePointerActive)
	{
		return FReply::Unhandled();
	}
	const FVector2D LocalPos = InGeometry.AbsoluteToLocal(InMouseEvent.GetScreenSpacePosition());
	if (!InMouseEvent.IsMouseButtonDown(EKeys::LeftMouseButton))
	{
		bMousePointerActive = false;
		HandlePointerUp(MousePointerIndex, InGeometry.GetLocalSize());
		return FReply::Handled().ReleaseMouseCapture();
	}
	HandlePointerMove(MousePointerIndex, LocalPos, InGeometry.GetLocalSize());
	return FReply::Handled();
}

FReply UCedarTouchOverlay::NativeOnMouseButtonUp(const FGeometry& InGeometry, const FPointerEvent& InMouseEvent)
{
	if (InMouseEvent.IsTouchEvent() || InMouseEvent.GetEffectingButton() != EKeys::LeftMouseButton)
	{
		return FReply::Unhandled();
	}
	if (!bMousePointerActive)
	{
		return FReply::Handled();
	}
	bMousePointerActive = false;
	HandlePointerUp(MousePointerIndex, InGeometry.GetLocalSize());
	return FReply::Handled().ReleaseMouseCapture();
}

void UCedarTouchOverlay::NativeOnMouseCaptureLost(const FCaptureLostEvent& CaptureLostEvent)
{
	Super::NativeOnMouseCaptureLost(CaptureLostEvent);
	const int32 PointerIndex = CaptureLostEvent.PointerIndex;
	if (PointerIndex == MousePointerIndex)
	{
		bMousePointerActive = false;
	}
	HandlePointerUp(PointerIndex, GetCachedGeometry().GetLocalSize());
}

FVector2D UCedarTouchOverlay::GetControlCenter(ECedarTouchControl Control, const FVector2D& LocalSize) const
{
	const int32 Index = static_cast<int32>(Control);
	if (!Controls.IsValidIndex(Index))
	{
		return LocalSize * 0.5;
	}
	return FVector2D(Controls[Index].CenterNorm.X * LocalSize.X, Controls[Index].CenterNorm.Y * LocalSize.Y);
}

FVector2D UCedarTouchOverlay::GetControlPixelSize(ECedarTouchControl Control, const FVector2D& LocalSize) const
{
	const int32 Index = static_cast<int32>(Control);
	if (!Controls.IsValidIndex(Index))
	{
		return FVector2D::ZeroVector;
	}
	const double SizeNorm = static_cast<double>(Controls[Index].SizeNorm);
	if (Control == ECedarTouchControl::LookPad)
	{
		const double Width = FMath::Min(LocalSize.X, SizeNorm * static_cast<double>(LookPadWidthPerSizeNorm) * LocalSize.X);
		const double Height = FMath::Min(LocalSize.Y, SizeNorm * LocalSize.Y);
		return FVector2D(Width, Height);
	}
	const double Diameter = SizeNorm * LocalSize.Y;
	return FVector2D(Diameter, Diameter);
}

float UCedarTouchOverlay::GetControlOpacity(ECedarTouchControl Control) const
{
	const int32 Index = static_cast<int32>(Control);
	return Controls.IsValidIndex(Index) ? Controls[Index].Opacity : FallbackControlOpacity;
}

void UCedarTouchOverlay::GetEditButtonRect(bool bResetButton, const FVector2D& LocalSize, FVector2D& OutPos, FVector2D& OutSize) const
{
	const double Height = static_cast<double>(EditButtonHeightNorm) * LocalSize.Y;
	const double Width = Height * static_cast<double>(EditButtonAspect);
	const double Gap = Height * static_cast<double>(EditButtonGapRatio);
	const double TotalWidth = Width * 2.0 + Gap;
	const double StartX = (LocalSize.X - TotalWidth) * 0.5;
	const double TopY = static_cast<double>(EditToolbarCenterYNorm) * LocalSize.Y - Height * 0.5;

	OutSize = FVector2D(Width, Height);
	OutPos = FVector2D(bResetButton ? StartX + Width + Gap : StartX, TopY);
}

bool UCedarTouchOverlay::IsPointInControl(ECedarTouchControl Control, const FVector2D& LocalPos,
	const FVector2D& LocalSize, float ExtraMarginPx) const
{
	const FVector2D Center = GetControlCenter(Control, LocalSize);
	const FVector2D Size = GetControlPixelSize(Control, LocalSize);
	const double Margin = static_cast<double>(ExtraMarginPx);

	if (Control == ECedarTouchControl::LookPad)
	{
		const FVector2D PaddedSize = Size + FVector2D(Margin * 2.0, Margin * 2.0);
		return IsPointInRect(LocalPos, Center - PaddedSize * 0.5, PaddedSize);
	}
	const double Radius = Size.X * 0.5 + Margin;
	return FVector2D::DistSquared(LocalPos, Center) <= Radius * Radius;
}

TOptional<ECedarTouchControl> UCedarTouchOverlay::HitTestActionButtons(const FVector2D& LocalPos, const FVector2D& LocalSize) const
{
	// If two customized buttons overlap, pick the one whose center is closest to the finger.
	TOptional<ECedarTouchControl> BestHit;
	double BestDistSq = TNumericLimits<double>::Max();

	for (const ECedarTouchControl Control : ActionButtons)
	{
		if (!IsPointInControl(Control, LocalPos, LocalSize, 0.f))
		{
			continue;
		}
		const double DistSq = FVector2D::DistSquared(LocalPos, GetControlCenter(Control, LocalSize));
		if (DistSq < BestDistSq)
		{
			BestDistSq = DistSq;
			BestHit = Control;
		}
	}
	return BestHit;
}

TOptional<ECedarTouchControl> UCedarTouchOverlay::HitTestGameplay(const FVector2D& LocalPos, const FVector2D& LocalSize) const
{
	// Buttons always win over MoveStick and LookPad so a touch on Fire/Aim/Crouch never leaks to look.
	if (const TOptional<ECedarTouchControl> ButtonHit = HitTestActionButtons(LocalPos, LocalSize))
	{
		return ButtonHit;
	}

	const FVector2D MoveCenter = GetControlCenter(ECedarTouchControl::MoveStick, LocalSize);
	const double MoveBaseRadius = GetControlPixelSize(ECedarTouchControl::MoveStick, LocalSize).X * 0.5;
	const double MoveZoneRadius = MoveBaseRadius * static_cast<double>(MoveZoneRadiusMultiplier);
	const bool bInLeftPlayArea = LocalPos.X < LocalSize.X * 0.45 && LocalPos.Y > LocalSize.Y * 0.20;
	if (!bMoveStickActive && (bInLeftPlayArea || FVector2D::DistSquared(LocalPos, MoveCenter) <= MoveZoneRadius * MoveZoneRadius))
	{
		return ECedarTouchControl::MoveStick;
	}

	if (!IsControlActive(ECedarTouchControl::LookPad)
		&& IsPointInControl(ECedarTouchControl::LookPad, LocalPos, LocalSize, 0.f))
	{
		return ECedarTouchControl::LookPad;
	}
	return TOptional<ECedarTouchControl>();
}

TOptional<ECedarTouchControl> UCedarTouchOverlay::HitTestEdit(const FVector2D& LocalPos, const FVector2D& LocalSize) const
{
	if (const TOptional<ECedarTouchControl> ButtonHit = HitTestActionButtons(LocalPos, LocalSize))
	{
		return ButtonHit;
	}
	if (IsPointInControl(ECedarTouchControl::MoveStick, LocalPos, LocalSize, 0.f))
	{
		return ECedarTouchControl::MoveStick;
	}
	if (IsPointInControl(ECedarTouchControl::LookPad, LocalPos, LocalSize, 0.f))
	{
		return ECedarTouchControl::LookPad;
	}
	return TOptional<ECedarTouchControl>();
}

void UCedarTouchOverlay::ClampControlCenter(ECedarTouchControl Control, const FVector2D& DesiredCenter, const FVector2D& LocalSize)
{
	const int32 Index = static_cast<int32>(Control);
	if (!Controls.IsValidIndex(Index) || !IsValidLocalSize(LocalSize))
	{
		return;
	}
	const FVector2D HalfSize = GetControlPixelSize(Control, LocalSize) * 0.5;
	const double MinX = FMath::Min(HalfSize.X, LocalSize.X * 0.5);
	const double MaxX = FMath::Max(LocalSize.X - HalfSize.X, LocalSize.X * 0.5);
	const double MinY = FMath::Min(HalfSize.Y, LocalSize.Y * 0.5);
	const double MaxY = FMath::Max(LocalSize.Y - HalfSize.Y, LocalSize.Y * 0.5);

	const double ClampedX = FMath::Clamp(DesiredCenter.X, MinX, MaxX);
	const double ClampedY = FMath::Clamp(DesiredCenter.Y, MinY, MaxY);
	Controls[Index].CenterNorm = FVector2D(ClampedX / LocalSize.X, ClampedY / LocalSize.Y);
}

bool UCedarTouchOverlay::HandlePointerDown(int32 PointerIndex, const FVector2D& LocalPos, const FVector2D& LocalSize)
{
	if (!IsValidLocalSize(LocalSize))
	{
		return false;
	}
	// Clean up any stale state if the platform reused a pointer index after a missed TouchEnded.
	if (ActivePointers.Contains(PointerIndex) || PointerPositions.Contains(PointerIndex))
	{
		HandlePointerUp(PointerIndex, LocalSize);
	}
	return bEditMode
		? HandleEditDown(PointerIndex, LocalPos, LocalSize)
		: HandleGameplayDown(PointerIndex, LocalPos, LocalSize);
}

void UCedarTouchOverlay::HandlePointerMove(int32 PointerIndex, const FVector2D& LocalPos, const FVector2D& LocalSize)
{
	if (!IsValidLocalSize(LocalSize))
	{
		return;
	}
	if (bEditMode)
	{
		HandleEditMove(PointerIndex, LocalPos, LocalSize);
	}
	else
	{
		HandleGameplayMove(PointerIndex, LocalPos, LocalSize);
	}
}

void UCedarTouchOverlay::HandlePointerUp(int32 PointerIndex, const FVector2D& LocalSize)
{
	if (bEditMode)
	{
		HandleEditUp(PointerIndex, LocalSize);
	}
	else
	{
		HandleGameplayUp(PointerIndex);
	}
}

bool UCedarTouchOverlay::HandleGameplayDown(int32 PointerIndex, const FVector2D& LocalPos, const FVector2D& LocalSize)
{
	const TOptional<ECedarTouchControl> Hit = HitTestGameplay(LocalPos, LocalSize);
	if (!Hit.IsSet())
	{
		return false;
	}

	const ECedarTouchControl Control = Hit.GetValue();
	// Prevent a second finger from hijacking a hold/stick/pad control that another finger already owns.
	if (IsControlActive(Control))
	{
		return false;
	}

	ActivePointers.Add(PointerIndex, Control);
	PointerPositions.Add(PointerIndex, LocalPos);

	if (Control == ECedarTouchControl::MoveStick)
	{
		// Floating stick: re-centre the base right under the landing finger so initial deflection is zero.
		bMoveStickActive = true;
		MoveStickOrigin = LocalPos;
		MoveStickKnobPos = LocalPos;
		MoveStickAxis = FVector2D::ZeroVector;
	}
	else if (Control != ECedarTouchControl::LookPad)
	{
		DispatchControlPress(Control);
	}
	return true;
}

void UCedarTouchOverlay::HandleGameplayMove(int32 PointerIndex, const FVector2D& LocalPos, const FVector2D& LocalSize)
{
	const ECedarTouchControl* ControlPtr = ActivePointers.Find(PointerIndex);
	if (ControlPtr == nullptr)
	{
		return;
	}

	const FVector2D* PrevPosPtr = PointerPositions.Find(PointerIndex);
	const FVector2D Delta = PrevPosPtr ? (LocalPos - *PrevPosPtr) : FVector2D::ZeroVector;
	PointerPositions.Add(PointerIndex, LocalPos);

	const ECedarTouchControl Control = *ControlPtr;
	if (Control == ECedarTouchControl::MoveStick)
	{
		UpdateMoveStick(LocalPos, LocalSize);
		return;
	}

	// Both LookPad and dragging while holding Fire steer the camera so the player can track targets mid-burst.
	if ((Control == ECedarTouchControl::LookPad || Control == ECedarTouchControl::Fire) && !Delta.IsNearlyZero())
	{
		if (ICedarTouchInput* Input = GetTouchInput())
		{
			Input->TouchLook(Delta);
		}
	}
}

void UCedarTouchOverlay::HandleGameplayUp(int32 PointerIndex)
{
	PointerPositions.Remove(PointerIndex);
	ECedarTouchControl Control;
	if (!ActivePointers.RemoveAndCopyValue(PointerIndex, Control))
	{
		return;
	}

	if (Control == ECedarTouchControl::MoveStick)
	{
		bMoveStickActive = false;
		MoveStickAxis = FVector2D::ZeroVector;
		if (ICedarTouchInput* Input = GetTouchInput())
		{
			Input->TouchMove(FVector2D::ZeroVector);
		}
		return;
	}
	DispatchControlRelease(Control);
}

void UCedarTouchOverlay::DispatchControlPress(ECedarTouchControl Control)
{
	ICedarTouchInput* Input = GetTouchInput();
	if (Input == nullptr)
	{
		return;
	}
	switch (Control)
	{
	case ECedarTouchControl::Fire:       Input->TouchFire(true); break;
	case ECedarTouchControl::Aim:        Input->TouchAim(!Input->IsTouchAiming()); break;
	case ECedarTouchControl::Crouch:     Input->TouchCrouch(); break;
	case ECedarTouchControl::Prone:      Input->TouchProne(); break;
	case ECedarTouchControl::Jump:       Input->TouchJump(); break;
	case ECedarTouchControl::Reload:     Input->TouchReload(); break;
	case ECedarTouchControl::SwapWeapon: Input->TouchSwapWeapon(); break;
	case ECedarTouchControl::Knife:      Input->TouchKnife(); break;
	case ECedarTouchControl::ToggleView: Input->TouchToggleView(); break;
	default: break;
	}
}

void UCedarTouchOverlay::DispatchControlRelease(ECedarTouchControl Control)
{
	ICedarTouchInput* Input = GetTouchInput();
	if (Input == nullptr)
	{
		return;
	}
	if (Control == ECedarTouchControl::Fire)
	{
		Input->TouchFire(false);
	}
}

void UCedarTouchOverlay::UpdateMoveStick(const FVector2D& LocalPos, const FVector2D& LocalSize)
{
	const double MaxTravel = FMath::Max(GetControlPixelSize(ECedarTouchControl::MoveStick, LocalSize).X * 0.5, 1.0);
	const FVector2D Offset = LocalPos - MoveStickOrigin;
	const double Dist = Offset.Size();
	const FVector2D Clamped = (Dist > MaxTravel) ? (Offset * (MaxTravel / Dist)) : Offset;
	MoveStickKnobPos = MoveStickOrigin + Clamped;

	const double NormDist = Clamped.Size() / MaxTravel;
	if (NormDist <= MoveStickDeadzone)
	{
		MoveStickAxis = FVector2D::ZeroVector;
		return;
	}

	// Screen Y points downward, so negate Y to map upward thumb movement to positive forward input.
	const double Remapped = (NormDist - MoveStickDeadzone) / (1.0 - MoveStickDeadzone);
	const FVector2D Dir = Clamped / Clamped.Size();
	MoveStickAxis = FVector2D(Dir.X * Remapped, -Dir.Y * Remapped);
}

void UCedarTouchOverlay::ReleaseAllGameplayInputs()
{
	TArray<int32> Pointers;
	ActivePointers.GetKeys(Pointers);
	for (const int32 PointerIndex : Pointers)
	{
		HandleGameplayUp(PointerIndex);
	}
	ActivePointers.Empty();
	PointerPositions.Empty();
	bMoveStickActive = false;
	MoveStickAxis = FVector2D::ZeroVector;
}

bool UCedarTouchOverlay::IsControlActive(ECedarTouchControl Control) const
{
	for (const TPair<int32, ECedarTouchControl>& Pair : ActivePointers)
	{
		if (Pair.Value == Control)
		{
			return true;
		}
	}
	return false;
}

ICedarTouchInput* UCedarTouchOverlay::GetTouchInput() const
{
	return Cast<ICedarTouchInput>(GetOwningPlayerPawn());
}

bool UCedarTouchOverlay::HandleEditDown(int32 PointerIndex, const FVector2D& LocalPos, const FVector2D& LocalSize)
{
	// Always test DONE and RESET first so a dragged control can never trap the user in edit mode.
	if (TryHandleEditToolbarTap(LocalPos, LocalSize))
	{
		return false;
	}
	if (EditDragPointer != INDEX_NONE)
	{
		return TryStartEditPinch(PointerIndex, LocalPos, LocalSize);
	}

	const TOptional<ECedarTouchControl> Hit = HitTestEdit(LocalPos, LocalSize);
	if (!Hit.IsSet())
	{
		SelectedControl.Reset();
		return false;
	}

	SelectedControl = Hit;
	EditDragPointer = PointerIndex;
	EditDragOffset = GetControlCenter(Hit.GetValue(), LocalSize) - LocalPos;
	PointerPositions.Add(PointerIndex, LocalPos);
	return true;
}

bool UCedarTouchOverlay::TryHandleEditToolbarTap(const FVector2D& LocalPos, const FVector2D& LocalSize)
{
	FVector2D DonePos, DoneSize, ResetPos, ResetSize;
	GetEditButtonRect(false, LocalSize, DonePos, DoneSize);
	GetEditButtonRect(true, LocalSize, ResetPos, ResetSize);
	if (IsPointInRect(LocalPos, DonePos, DoneSize))
	{
		SetEditMode(false);
		SaveLayout();
		return true;
	}
	if (IsPointInRect(LocalPos, ResetPos, ResetSize))
	{
		ResetLayout();
		return true;
	}
	return false;
}

bool UCedarTouchOverlay::TryStartEditPinch(int32 PointerIndex, const FVector2D& LocalPos, const FVector2D& LocalSize)
{
	// A second finger landing on the control already being dragged initiates pinch-to-resize.
	if (EditPinchPointer != INDEX_NONE || !SelectedControl.IsSet())
	{
		return false;
	}
	const ECedarTouchControl Control = SelectedControl.GetValue();
	const int32 Index = static_cast<int32>(Control);
	const FVector2D* FirstPos = PointerPositions.Find(EditDragPointer);
	if (FirstPos == nullptr || !Controls.IsValidIndex(Index)
		|| !IsPointInControl(Control, LocalPos, LocalSize, EditPinchMarginPx))
	{
		return false;
	}

	EditPinchPointer = PointerIndex;
	PointerPositions.Add(PointerIndex, LocalPos);
	PinchStartDistance = FMath::Max(FVector2D::Distance(*FirstPos, LocalPos), MinPinchDistancePx);
	PinchStartSizeNorm = Controls[Index].SizeNorm;
	return true;
}

void UCedarTouchOverlay::HandleEditMove(int32 PointerIndex, const FVector2D& LocalPos, const FVector2D& LocalSize)
{
	if (!SelectedControl.IsSet() || (PointerIndex != EditDragPointer && PointerIndex != EditPinchPointer))
	{
		return;
	}
	PointerPositions.Add(PointerIndex, LocalPos);

	if (EditDragPointer != INDEX_NONE && EditPinchPointer != INDEX_NONE)
	{
		UpdateEditPinch(LocalSize);
		return;
	}
	if (PointerIndex == EditDragPointer)
	{
		ClampControlCenter(SelectedControl.GetValue(), LocalPos + EditDragOffset, LocalSize);
	}
}

void UCedarTouchOverlay::HandleEditUp(int32 PointerIndex, const FVector2D& LocalSize)
{
	PointerPositions.Remove(PointerIndex);
	if (PointerIndex != EditDragPointer && PointerIndex != EditPinchPointer)
	{
		return;
	}

	if (PointerIndex == EditPinchPointer)
	{
		EditPinchPointer = INDEX_NONE;
	}
	else if (PointerIndex == EditDragPointer)
	{
		// Promote the surviving pinch finger to keep dragging smoothly without snapping the control.
		EditDragPointer = EditPinchPointer;
		EditPinchPointer = INDEX_NONE;
	}

	if (EditDragPointer != INDEX_NONE && SelectedControl.IsSet() && IsValidLocalSize(LocalSize))
	{
		if (const FVector2D* RemainingPos = PointerPositions.Find(EditDragPointer))
		{
			EditDragOffset = GetControlCenter(SelectedControl.GetValue(), LocalSize) - *RemainingPos;
		}
	}
}

void UCedarTouchOverlay::UpdateEditPinch(const FVector2D& LocalSize)
{
	const FVector2D* PosA = PointerPositions.Find(EditDragPointer);
	const FVector2D* PosB = PointerPositions.Find(EditPinchPointer);
	if (PosA == nullptr || PosB == nullptr || !SelectedControl.IsSet())
	{
		return;
	}

	const ECedarTouchControl Control = SelectedControl.GetValue();
	const int32 Index = static_cast<int32>(Control);
	if (!Controls.IsValidIndex(Index))
	{
		return;
	}

	const double CurrentDist = FMath::Max(FVector2D::Distance(*PosA, *PosB), MinPinchDistancePx);
	const float Scale = static_cast<float>(CurrentDist / PinchStartDistance);
	const float MinSize = (Control == ECedarTouchControl::LookPad) ? MinLookPadSizeNorm : MinButtonSizeNorm;
	const float MaxSize = (Control == ECedarTouchControl::LookPad) ? MaxLookPadSizeNorm : MaxButtonSizeNorm;
	Controls[Index].SizeNorm = FMath::Clamp(PinchStartSizeNorm * Scale, MinSize, MaxSize);

	// Re-clamp the center so enlarging a control near the screen edge never pushes it off-screen.
	ClampControlCenter(Control, GetControlCenter(Control, LocalSize), LocalSize);
}

void UCedarTouchOverlay::ClearEditPointers()
{
	EditDragPointer = INDEX_NONE;
	EditPinchPointer = INDEX_NONE;
	PointerPositions.Empty();
}

int32 UCedarTouchOverlay::DrawLookPad(const FGeometry& Geom, FSlateWindowElementList& OutDrawElements, int32 LayerId) const
{
	if (!bEditMode)
	{
		// Keep the look drag zone invisible during gameplay so no faint rectangle line cuts the screen.
		return LayerId;
	}
	const FVector2D LocalSize = Geom.GetLocalSize();
	const FVector2D Center = GetControlCenter(ECedarTouchControl::LookPad, LocalSize);
	const FVector2D Size = GetControlPixelSize(ECedarTouchControl::LookPad, LocalSize);
	const FVector2D TopLeft = Center - Size * 0.5;
	const float Opacity = GetControlOpacity(ECedarTouchControl::LookPad);

	const bool bSelected = bEditMode && SelectedControl.IsSet() && SelectedControl.GetValue() == ECedarTouchControl::LookPad;
	const FSlateBrush* Brush = !bEditMode ? &LookPadBrush : (bSelected ? &RoundedRectHighlightBrush : &RoundedRectBrush);
	const FLinearColor Fill = !bEditMode ? FillLookGameplay.ToLinear(Opacity)
		: (bSelected ? FillSelectedTint.ToLinear() : FillLookEdit.ToLinear());

	FSlateDrawElement::MakeBox(
		OutDrawElements,
		LayerId,
		Geom.ToPaintGeometry(FVector2f(Size), FSlateLayoutTransform(FVector2f(TopLeft))),
		Brush,
		ESlateDrawEffect::None,
		Fill);

	if (bEditMode)
	{
		const float FontSize = static_cast<float>(LocalSize.Y) * LookEditLabelFontRatio;
		DrawCenteredLabel(FString(GetControlLabel(ECedarTouchControl::LookPad)), Center,
			static_cast<float>(Size.X) * ButtonLabelMaxWidthRatio, FontSize, EditLabelColorSpec.ToLinear(),
			Geom, OutDrawElements, LayerId + 1);
	}
	return LayerId + 2;
}

int32 UCedarTouchOverlay::DrawMoveStick(const FGeometry& Geom, FSlateWindowElementList& OutDrawElements, int32 LayerId) const
{
	const FVector2D LocalSize = Geom.GetLocalSize();
	const FVector2D BaseSize = GetControlPixelSize(ECedarTouchControl::MoveStick, LocalSize);
	const FVector2D RestCenter = GetControlCenter(ECedarTouchControl::MoveStick, LocalSize);
	const FVector2D BaseCenter = (!bEditMode && bMoveStickActive) ? MoveStickOrigin : RestCenter;
	const FVector2D KnobCenter = (!bEditMode && bMoveStickActive) ? MoveStickKnobPos : RestCenter;
	const FVector2D KnobSize = BaseSize * static_cast<double>(MoveKnobSizeRatio);

	const float Opacity = GetControlOpacity(ECedarTouchControl::MoveStick);
	const bool bSelected = bEditMode && SelectedControl.IsSet() && SelectedControl.GetValue() == ECedarTouchControl::MoveStick;
	const FSlateBrush* BaseBrush = bSelected ? &CircleHighlightBrush : &CircleBrush;
	const FLinearColor BaseFill = bSelected ? FillSelectedTint.ToLinear() : FillStickBase.ToLinear(Opacity);

	FSlateDrawElement::MakeBox(
		OutDrawElements,
		LayerId,
		Geom.ToPaintGeometry(FVector2f(BaseSize), FSlateLayoutTransform(FVector2f(BaseCenter - BaseSize * 0.5))),
		BaseBrush,
		ESlateDrawEffect::None,
		BaseFill);

	FSlateDrawElement::MakeBox(
		OutDrawElements,
		LayerId + 1,
		Geom.ToPaintGeometry(FVector2f(KnobSize), FSlateLayoutTransform(FVector2f(KnobCenter - KnobSize * 0.5))),
		&KnobBrush,
		ESlateDrawEffect::None,
		FillStickKnob.ToLinear(Opacity));

	if (bEditMode)
	{
		const float Diameter = static_cast<float>(BaseSize.X);
		DrawCenteredLabel(FString(GetControlLabel(ECedarTouchControl::MoveStick)), BaseCenter,
			Diameter * ButtonLabelMaxWidthRatio, Diameter * ButtonFontRatio, EditLabelColorSpec.ToLinear(),
			Geom, OutDrawElements, LayerId + 2);
	}
	return LayerId + 3;
}

int32 UCedarTouchOverlay::DrawActionButton(ECedarTouchControl Control, const FGeometry& Geom,
	FSlateWindowElementList& OutDrawElements, int32 LayerId) const
{
	const FVector2D LocalSize = Geom.GetLocalSize();
	const FVector2D Center = GetControlCenter(Control, LocalSize);
	const FVector2D Size = GetControlPixelSize(Control, LocalSize);
	const FVector2D TopLeft = Center - Size * 0.5;

	const float Opacity = GetControlOpacity(Control);
	const bool bSelected = bEditMode && SelectedControl.IsSet() && SelectedControl.GetValue() == Control;
	const ICedarTouchInput* Input = !bEditMode ? GetTouchInput() : nullptr;
	const bool bToggledOn = Input != nullptr && ((Control == ECedarTouchControl::Aim && Input->IsTouchAiming())
		|| (Control == ECedarTouchControl::Crouch && Input->IsTouchCrouching())
		|| (Control == ECedarTouchControl::Prone && Input->IsTouchProning()));
	const bool bPressed = (!bEditMode && IsControlActive(Control)) || bToggledOn;
	const bool bIsFire = (Control == ECedarTouchControl::Fire);
	const FSlateBrush* Brush = bSelected ? &CircleHighlightBrush : &CircleBrush;

	FLinearColor Fill;
	if (bSelected)
	{
		Fill = FillSelectedTint.ToLinear();
	}
	else if (bIsFire)
	{
		Fill = bPressed ? FillFirePressed.ToLinear(Opacity) : FillFireNormal.ToLinear(Opacity);
	}
	else
	{
		Fill = bPressed ? FillButtonPressed.ToLinear(Opacity) : FillButtonNormal.ToLinear(Opacity);
	}

	FSlateDrawElement::MakeBox(
		OutDrawElements,
		LayerId,
		Geom.ToPaintGeometry(FVector2f(Size), FSlateLayoutTransform(FVector2f(TopLeft))),
		Brush,
		ESlateDrawEffect::None,
		Fill);

	const float Diameter = static_cast<float>(Size.X);
	const float LabelAlpha = bEditMode ? 1.f : FMath::Max(Opacity, MinButtonLabelAlpha);
	DrawCenteredLabel(FString(GetControlLabel(Control)), Center, Diameter * ButtonLabelMaxWidthRatio,
		Diameter * ButtonFontRatio, LabelColorSpec.ToLinear(LabelAlpha), Geom, OutDrawElements, LayerId + 1);
	return LayerId + 2;
}

int32 UCedarTouchOverlay::DrawEditToolbar(const FGeometry& Geom, FSlateWindowElementList& OutDrawElements, int32 LayerId) const
{
	const FVector2D LocalSize = Geom.GetLocalSize();
	FVector2D DonePos, DoneSize, ResetPos, ResetSize;
	GetEditButtonRect(false, LocalSize, DonePos, DoneSize);
	GetEditButtonRect(true, LocalSize, ResetPos, ResetSize);

	FSlateDrawElement::MakeBox(
		OutDrawElements,
		LayerId,
		Geom.ToPaintGeometry(FVector2f(DoneSize), FSlateLayoutTransform(FVector2f(DonePos))),
		&RoundedRectBrush,
		ESlateDrawEffect::None,
		FillDoneButton.ToLinear());

	FSlateDrawElement::MakeBox(
		OutDrawElements,
		LayerId,
		Geom.ToPaintGeometry(FVector2f(ResetSize), FSlateLayoutTransform(FVector2f(ResetPos))),
		&RoundedRectBrush,
		ESlateDrawEffect::None,
		FillResetButton.ToLinear());

	const float FontSize = static_cast<float>(DoneSize.Y) * ToolbarFontRatio;
	const float MaxWidth = static_cast<float>(DoneSize.X) * ToolbarLabelMaxWidthRatio;
	DrawCenteredLabel(FString(TEXT("DONE")), DonePos + DoneSize * 0.5, MaxWidth, FontSize,
		LabelColorSpec.ToLinear(), Geom, OutDrawElements, LayerId + 1);
	DrawCenteredLabel(FString(TEXT("RESET")), ResetPos + ResetSize * 0.5, MaxWidth, FontSize,
		LabelColorSpec.ToLinear(), Geom, OutDrawElements, LayerId + 1);
	return LayerId + 2;
}

void UCedarTouchOverlay::DrawCenteredLabel(const FString& Label, const FVector2D& Center, float MaxWidth,
	float PreferredFontSize, const FLinearColor& Color, const FGeometry& Geom,
	FSlateWindowElementList& OutDrawElements, int32 LayerId) const
{
	float FontSize = FMath::Clamp(PreferredFontSize, MinFontSize, MaxFontSize);
	FSlateFontInfo FontInfo = FCoreStyle::GetDefaultFontStyle("Bold", FontSize);
	FVector2D TextSize = MeasureSlateText(Label, FontInfo);

	// Scale the font down when a label would otherwise overflow a small or user-shrunk control.
	if (MaxWidth > MinLabelFitWidthPx && TextSize.X > static_cast<double>(MaxWidth))
	{
		const float Scale = MaxWidth / static_cast<float>(TextSize.X);
		FontSize = FMath::Max(MinFontSize, FontSize * Scale);
		FontInfo = FCoreStyle::GetDefaultFontStyle("Bold", FontSize);
		TextSize = MeasureSlateText(Label, FontInfo);
	}

	const FVector2D TextPos = Center - TextSize * 0.5;
	FSlateDrawElement::MakeText(
		OutDrawElements,
		LayerId,
		Geom.ToPaintGeometry(FVector2f(TextSize), FSlateLayoutTransform(FVector2f(TextPos))),
		Label,
		FontInfo,
		ESlateDrawEffect::None,
		Color);
}
