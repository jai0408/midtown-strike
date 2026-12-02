#include "CedarMainMenu.h"

#include "CedarSettingsSave.h"
#include "Fonts/FontMeasure.h"
#include "Fonts/SlateFontInfo.h"
#include "Framework/Application/SlateApplication.h"
#include "GameFramework/PlayerController.h"
#include "InputCoreTypes.h"
#include "Rendering/DrawElements.h"
#include "Rendering/SlateLayoutTransform.h"
#include "Rendering/SlateRenderer.h"
#include "Styling/CoreStyle.h"
#include "Styling/SlateBrush.h"

namespace
{
	constexpr int32 MousePointerIndex = 0;

	// Reference viewport height used to scale font sizes cleanly from 720p Mac to 1080p phone.
	constexpr float ReferenceViewportHeight = 1080.f;
	constexpr float MinFontSize = 10.f;
	constexpr float MaxFontSize = 120.f;
	constexpr float MinLabelFitWidthPx = 1.f;
	constexpr double FallbackFontHeightRatio = 1.35;
	constexpr double FallbackCharAspect = 0.60;

	// Base typography sizes at 1080p.
	constexpr float TitleFontSize1080 = 58.f;
	constexpr float SubtitleFontSize1080 = 22.f;
	constexpr float HeaderFontSize1080 = 42.f;
	constexpr float SectionLabelFontSize1080 = 20.f;
	constexpr float PlayButtonFontSize1080 = 34.f;
	constexpr float ButtonFontSize1080 = 22.f;
	constexpr float PostMatchFontSize1080 = 24.f;
	constexpr float ButtonLabelMaxWidthRatio = 0.86f;
	constexpr float SliderLabelMaxWidthRatio = 0.72f;
	constexpr float SliderValueMaxWidthRatio = 0.24f;

	// Shared panel and content sizing (bounded in both viewport width and height so 16:9 and 19.5:9 look balanced).
	constexpr double ContentMaxWidthNormX = 0.72;
	constexpr double ContentWidthPerHeight = 1.15;
	constexpr double PanelHorizontalPadNormY = 0.12;
	constexpr double PanelTopYNorm = 0.08;
	constexpr double PanelHeightNorm = 0.84;
	constexpr double DividerHeightNorm = 0.003;
	constexpr double MainDividerWidthRatio = 0.45;
	constexpr double SettingsDividerWidthRatio = 0.35;
	constexpr double OptionGapNormY = 0.02;

	// Main page vertical layout (all touch targets >= 10% of screen height).
	constexpr double MainTitleCenterYNorm = 0.180;
	constexpr double MainSubtitleCenterYNorm = 0.250;
	constexpr double MainDividerCenterYNorm = 0.300;
	constexpr double MainDiffLabelCenterYNorm = 0.350;
	constexpr double MainDiffTopYNorm = 0.390;
	constexpr double MainDiffHeightNorm = 0.105;
	constexpr double MainActionWidthRatio = 0.62;
	constexpr double MainPlayTopYNorm = 0.550;
	constexpr double MainPlayHeightNorm = 0.130;
	constexpr double MainSubRowTopYNorm = 0.730;
	constexpr double MainSubRowHeightNorm = 0.100;
	constexpr double MainSubGapNormY = 0.025;
	constexpr int32 DifficultyOptionCount = 4;
	constexpr int32 MainSubButtonCount = 2;

	// Settings page vertical layout (sliders and selector buttons >= 9.5% of screen height).
	constexpr double SettingsHeaderCenterYNorm = 0.155;
	constexpr double SettingsDividerCenterYNorm = 0.205;
	constexpr double SensLabelCenterYNorm = 0.260;
	constexpr double SensSliderTopYNorm = 0.290;
	constexpr double AimLabelCenterYNorm = 0.430;
	constexpr double AimSliderTopYNorm = 0.460;
	constexpr double SliderHitHeightNorm = 0.095;
	constexpr double SliderTrackHeightNorm = 0.018;
	constexpr double SliderThumbDiameterNorm = 0.048;
	constexpr double GfxLabelCenterYNorm = 0.600;
	constexpr double GfxRowTopYNorm = 0.630;
	constexpr double GfxRowHeightNorm = 0.100;
	constexpr double SettingsBackWidthRatio = 0.36;
	constexpr double SettingsBackTopYNorm = 0.775;
	constexpr double SettingsBackHeightNorm = 0.100;
	constexpr int32 GraphicsOptionCount = 3;

	// PostMatch page layout sits cleanly below ACedarHUD's centered scoreboard (which ends around Y = 0.704).
	constexpr double PostMatchMaxWidthNormX = 0.55;
	constexpr double PostMatchWidthPerHeight = 0.72;
	constexpr double PostMatchTopYNorm = 0.785;
	constexpr double PostMatchHeightNorm = 0.105;
	constexpr double PostMatchGapNormY = 0.03;
	constexpr int32 PostMatchButtonCount = 2;

	// Slider precision and formatting constants.
	constexpr float SensitivityQuantizeScale = 10.f;
	constexpr float AimAssistQuantizeScale = 100.f;
	constexpr float PercentMultiplier = 100.f;
	constexpr float ValueChangeEpsilon = 0.001f;

	// Brush geometry constants.
	constexpr float PanelCornerRadius = 16.f;
	constexpr float ButtonCornerRadius = 10.f;
	constexpr float SliderCornerRadius = 6.f;
	constexpr float PanelOutlineWidth = 2.0f;
	constexpr float ButtonOutlineWidth = 2.0f;
	constexpr float AccentOutlineWidth = 2.5f;
	constexpr float SelectedOutlineWidth = 3.5f;
	constexpr float SliderTrackOutlineWidth = 1.5f;
	constexpr float SliderThumbOutlineWidth = 2.5f;
	constexpr float SliderThumbActiveOutlineWidth = 3.5f;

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

	// Palette anchored on Alpha team blue (0.35, 0.75, 1.0), white text, and dark translucent panels.
	constexpr FColorSpec AccentAlphaBlue{ 0.35f, 0.75f, 1.00f, 1.00f };
	constexpr FColorSpec OutlinePanel{ 0.35f, 0.75f, 1.00f, 0.35f };
	constexpr FColorSpec OutlineButton{ 0.65f, 0.75f, 0.85f, 0.45f };
	constexpr FColorSpec OutlineAccent{ 0.35f, 0.75f, 1.00f, 0.95f };
	constexpr FColorSpec OutlineSelected{ 0.65f, 0.90f, 1.00f, 1.00f };
	constexpr FColorSpec OutlineSliderTrack{ 0.55f, 0.68f, 0.82f, 0.45f };
	constexpr FColorSpec OutlineThumbActive{ 1.00f, 1.00f, 1.00f, 1.00f };

	constexpr FColorSpec FillBackdrop{ 0.02f, 0.04f, 0.07f, 0.56f };
	constexpr FColorSpec FillPanel{ 0.05f, 0.08f, 0.13f, 0.78f };
	constexpr FColorSpec FillPrimaryNormal{ 0.14f, 0.44f, 0.68f, 0.92f };
	constexpr FColorSpec FillPrimaryPressed{ 0.26f, 0.62f, 0.88f, 0.98f };
	constexpr FColorSpec FillSecondaryNormal{ 0.07f, 0.10f, 0.16f, 0.84f };
	constexpr FColorSpec FillSecondaryPressed{ 0.16f, 0.30f, 0.46f, 0.94f };
	constexpr FColorSpec FillSelectedNormal{ 0.15f, 0.42f, 0.64f, 0.90f };
	constexpr FColorSpec FillSelectedPressed{ 0.24f, 0.56f, 0.82f, 0.96f };
	constexpr FColorSpec FillSliderTrack{ 0.07f, 0.10f, 0.15f, 0.92f };
	constexpr FColorSpec FillSliderThumb{ 0.92f, 0.97f, 1.00f, 1.00f };
	constexpr FColorSpec FillSliderThumbActive{ 0.65f, 0.90f, 1.00f, 1.00f };

	constexpr FColorSpec TextWhite{ 1.00f, 1.00f, 1.00f, 0.98f };
	constexpr FColorSpec TextMutedWhite{ 0.82f, 0.88f, 0.95f, 0.90f };
	constexpr float DividerAlpha = 0.55f;

	bool IsValidLocalSize(const FVector2D& Size)
	{
		return Size.X > KINDA_SMALL_NUMBER && Size.Y > KINDA_SMALL_NUMBER;
	}

	bool IsPointInRect(const FVector2D& Point, const FVector2D& TopLeft, const FVector2D& Size)
	{
		return Point.X >= TopLeft.X && Point.X <= TopLeft.X + Size.X
			&& Point.Y >= TopLeft.Y && Point.Y <= TopLeft.Y + Size.Y;
	}

	float ScaleFontSize(float BaseSize1080, const FVector2D& LocalSize)
	{
		const float Scale = static_cast<float>(LocalSize.Y) / ReferenceViewportHeight;
		return FMath::Clamp(BaseSize1080 * Scale, MinFontSize, MaxFontSize);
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

	float QuantizeAndClamp(float Value, float QuantizeScale, float MinVal, float MaxVal)
	{
		const float Snapped = FMath::RoundToFloat(Value * QuantizeScale) / QuantizeScale;
		return FMath::Clamp(Snapped, MinVal, MaxVal);
	}
}

UCedarMainMenu::UCedarMainMenu(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
	, BackdropBrush(FLinearColor::White, 0.f)
	, PanelBrush(FLinearColor::White, PanelCornerRadius, OutlinePanel.ToLinear(), PanelOutlineWidth)
	, ButtonBrush(FLinearColor::White, ButtonCornerRadius, OutlineButton.ToLinear(), ButtonOutlineWidth)
	, AccentButtonBrush(FLinearColor::White, ButtonCornerRadius, OutlineAccent.ToLinear(), AccentOutlineWidth)
	, SelectedBrush(FLinearColor::White, ButtonCornerRadius, OutlineSelected.ToLinear(), SelectedOutlineWidth)
	, SliderTrackBrush(FLinearColor::White, SliderCornerRadius, OutlineSliderTrack.ToLinear(), SliderTrackOutlineWidth)
	, SliderFillBrush(FLinearColor::White, SliderCornerRadius)
	, SliderThumbBrush(FLinearColor::White, 0.f, OutlineAccent.ToLinear(), SliderThumbOutlineWidth)
	, SliderThumbActiveBrush(FLinearColor::White, 0.f, OutlineThumbActive.ToLinear(), SliderThumbActiveOutlineWidth)
{
	// HalfHeightRadius turns the square thumb box into a crisp circle at any resolution.
	SliderThumbBrush.OutlineSettings.RoundingType = ESlateBrushRoundingType::HalfHeightRadius;
	SliderThumbActiveBrush.OutlineSettings.RoundingType = ESlateBrushRoundingType::HalfHeightRadius;
}

void UCedarMainMenu::ShowMain()
{
	ResetInteractionState();
	RefreshSettingsFromHost();
	ActivePage = EPage::Main;
	SetVisibility(ESlateVisibility::Visible);
}

void UCedarMainMenu::ShowPostMatch()
{
	ResetInteractionState();
	RefreshSettingsFromHost();
	ActivePage = EPage::PostMatch;
	SetVisibility(ESlateVisibility::Visible);
}

void UCedarMainMenu::HideMenu()
{
	ResetInteractionState();
	ActivePage = EPage::None;
	SetVisibility(ESlateVisibility::Collapsed);
}

bool UCedarMainMenu::IsShowingMenu() const
{
	// Check GetVisibility() directly rather than IsVisible() so this stays accurate before AddToViewport builds Slate.
	const ESlateVisibility Vis = GetVisibility();
	return ActivePage != EPage::None
		&& Vis != ESlateVisibility::Collapsed
		&& Vis != ESlateVisibility::Hidden;
}

void UCedarMainMenu::NativeConstruct()
{
	Super::NativeConstruct();
	RefreshSettingsFromHost();
	// UUserWidget defaults to SelfHitTestInvisible; set Visible when showing so touch/mouse events reach this widget.
	SetVisibility(ActivePage == EPage::None ? ESlateVisibility::Collapsed : ESlateVisibility::Visible);
}

void UCedarMainMenu::NativeDestruct()
{
	ResetInteractionState();
	Super::NativeDestruct();
}

int32 UCedarMainMenu::NativePaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry,
	const FSlateRect& MyCullingRect, FSlateWindowElementList& OutDrawElements, int32 LayerId,
	const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	int32 Layer = Super::NativePaint(Args, AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle, bParentEnabled);
	if (!IsShowingMenu() || !IsValidLocalSize(AllottedGeometry.GetLocalSize()))
	{
		return Layer;
	}
	switch (ActivePage)
	{
	case EPage::Main:      return DrawMainPage(AllottedGeometry, OutDrawElements, Layer);
	case EPage::Settings:  return DrawSettingsPage(AllottedGeometry, OutDrawElements, Layer);
	case EPage::PostMatch: return DrawPostMatchPage(AllottedGeometry, OutDrawElements, Layer);
	default:               return Layer;
	}
}

FReply UCedarMainMenu::NativeOnTouchStarted(const FGeometry& InGeometry, const FPointerEvent& InGestureEvent)
{
	if (!IsShowingMenu())
	{
		return FReply::Unhandled();
	}
	const int32 PointerIndex = static_cast<int32>(InGestureEvent.GetPointerIndex());
	const FVector2D LocalPos = InGeometry.AbsoluteToLocal(InGestureEvent.GetScreenSpacePosition());
	const FVector2D LocalSize = InGeometry.GetLocalSize();
	if (HandlePointerDown(PointerIndex, LocalPos, LocalSize))
	{
		// Capture the finger so dragging off a slider or button still delivers TouchEnded cleanly.
		return FReply::Handled().CaptureMouse(TakeWidget());
	}
	return (IsFullScreenPage() || IsPointOverControl(LocalPos, LocalSize)) ? FReply::Handled() : FReply::Unhandled();
}

FReply UCedarMainMenu::NativeOnTouchMoved(const FGeometry& InGeometry, const FPointerEvent& InGestureEvent)
{
	if (!IsShowingMenu())
	{
		return FReply::Unhandled();
	}
	const int32 PointerIndex = static_cast<int32>(InGestureEvent.GetPointerIndex());
	const FVector2D LocalPos = InGeometry.AbsoluteToLocal(InGestureEvent.GetScreenSpacePosition());
	const FVector2D LocalSize = InGeometry.GetLocalSize();
	if (HandlePointerMove(PointerIndex, LocalPos, LocalSize))
	{
		return FReply::Handled();
	}
	return (IsFullScreenPage() || IsPointOverControl(LocalPos, LocalSize)) ? FReply::Handled() : FReply::Unhandled();
}

FReply UCedarMainMenu::NativeOnTouchEnded(const FGeometry& InGeometry, const FPointerEvent& InGestureEvent)
{
	if (!IsShowingMenu())
	{
		return FReply::Unhandled();
	}
	const int32 PointerIndex = static_cast<int32>(InGestureEvent.GetPointerIndex());
	const FVector2D LocalPos = InGeometry.AbsoluteToLocal(InGestureEvent.GetScreenSpacePosition());
	const FVector2D LocalSize = InGeometry.GetLocalSize();
	if (HandlePointerUp(PointerIndex, LocalPos, LocalSize, true))
	{
		return FReply::Handled().ReleaseMouseCapture();
	}
	return (IsFullScreenPage() || IsPointOverControl(LocalPos, LocalSize)) ? FReply::Handled() : FReply::Unhandled();
}

FReply UCedarMainMenu::NativeOnMouseButtonDown(const FGeometry& InGeometry, const FPointerEvent& InMouseEvent)
{
	// Ignore touch-synthesized mouse events so touchscreens never double-trigger pointer 0.
	if (InMouseEvent.IsTouchEvent() || !IsShowingMenu())
	{
		return FReply::Unhandled();
	}
	const FVector2D LocalPos = InGeometry.AbsoluteToLocal(InMouseEvent.GetScreenSpacePosition());
	const FVector2D LocalSize = InGeometry.GetLocalSize();
	if (InMouseEvent.GetEffectingButton() != EKeys::LeftMouseButton)
	{
		return (IsFullScreenPage() || IsPointOverControl(LocalPos, LocalSize)) ? FReply::Handled() : FReply::Unhandled();
	}
	if (HandlePointerDown(MousePointerIndex, LocalPos, LocalSize))
	{
		bMousePointerActive = true;
		return FReply::Handled().CaptureMouse(TakeWidget());
	}
	return IsFullScreenPage() ? FReply::Handled() : FReply::Unhandled();
}

FReply UCedarMainMenu::NativeOnMouseMove(const FGeometry& InGeometry, const FPointerEvent& InMouseEvent)
{
	if (InMouseEvent.IsTouchEvent() || !IsShowingMenu())
	{
		return FReply::Unhandled();
	}
	const FVector2D LocalPos = InGeometry.AbsoluteToLocal(InMouseEvent.GetScreenSpacePosition());
	const FVector2D LocalSize = InGeometry.GetLocalSize();
	if (bMousePointerActive)
	{
		if (!InMouseEvent.IsMouseButtonDown(EKeys::LeftMouseButton))
		{
			bMousePointerActive = false;
			HandlePointerUp(MousePointerIndex, LocalPos, LocalSize, false);
			return FReply::Handled().ReleaseMouseCapture();
		}
		HandlePointerMove(MousePointerIndex, LocalPos, LocalSize);
		return FReply::Handled();
	}
	return (IsFullScreenPage() || IsPointOverControl(LocalPos, LocalSize)) ? FReply::Handled() : FReply::Unhandled();
}

FReply UCedarMainMenu::NativeOnMouseButtonUp(const FGeometry& InGeometry, const FPointerEvent& InMouseEvent)
{
	if (InMouseEvent.IsTouchEvent() || !IsShowingMenu())
	{
		return FReply::Unhandled();
	}
	const FVector2D LocalPos = InGeometry.AbsoluteToLocal(InMouseEvent.GetScreenSpacePosition());
	const FVector2D LocalSize = InGeometry.GetLocalSize();
	if (InMouseEvent.GetEffectingButton() != EKeys::LeftMouseButton || !bMousePointerActive)
	{
		return (IsFullScreenPage() || IsPointOverControl(LocalPos, LocalSize)) ? FReply::Handled() : FReply::Unhandled();
	}
	bMousePointerActive = false;
	HandlePointerUp(MousePointerIndex, LocalPos, LocalSize, true);
	return FReply::Handled().ReleaseMouseCapture();
}

void UCedarMainMenu::NativeOnMouseCaptureLost(const FCaptureLostEvent& CaptureLostEvent)
{
	Super::NativeOnMouseCaptureLost(CaptureLostEvent);
	if (CaptureLostEvent.PointerIndex == MousePointerIndex)
	{
		bMousePointerActive = false;
	}
	// Cancel any in-flight tap without activating the button when focus or capture is interrupted.
	HandlePointerUp(CaptureLostEvent.PointerIndex, FVector2D::ZeroVector, GetCachedGeometry().GetLocalSize(), false);
}

ICedarMenuHost* UCedarMainMenu::GetMenuHost() const
{
	return Cast<ICedarMenuHost>(GetOwningPlayer());
}

void UCedarMainMenu::RefreshSettingsFromHost()
{
	if (const ICedarMenuHost* Host = GetMenuHost())
	{
		Settings = UCedarSettingsSave::Sanitize(Host->MenuGetSettings());
		return;
	}
	Settings = UCedarSettingsSave::LoadOrDefault();
}

void UCedarMainMenu::ApplySettingsToHost() const
{
	if (ICedarMenuHost* Host = GetMenuHost())
	{
		Host->MenuApplySettings(Settings);
	}
}

void UCedarMainMenu::ResetInteractionState()
{
	ActivePointerIndex = INDEX_NONE;
	PressedButton = EButtonId::None;
	bPressedButtonHovered = false;
	ActiveSlider = ESliderId::None;
	bMousePointerActive = false;
}

bool UCedarMainMenu::IsFullScreenPage() const
{
	return ActivePage == EPage::Main || ActivePage == EPage::Settings;
}

double UCedarMainMenu::GetContentWidth(const FVector2D& LocalSize) const
{
	return FMath::Min(LocalSize.X * ContentMaxWidthNormX, LocalSize.Y * ContentWidthPerHeight);
}

UCedarMainMenu::FMenuRect UCedarMainMenu::GetPanelRect(const FVector2D& LocalSize) const
{
	const double PanelW = GetContentWidth(LocalSize) + LocalSize.Y * PanelHorizontalPadNormY;
	const double PanelH = LocalSize.Y * PanelHeightNorm;
	const double PanelX = (LocalSize.X - PanelW) * 0.5;
	const double PanelY = LocalSize.Y * PanelTopYNorm;
	return { FVector2D(PanelX, PanelY), FVector2D(PanelW, PanelH) };
}

UCedarMainMenu::FMenuRect UCedarMainMenu::GetButtonRect(EButtonId Button, const FVector2D& LocalSize) const
{
	auto MakeRowSlot = [&LocalSize](double RowWidth, double TopYNorm, double HeightNorm,
		int32 Index, int32 Count, double GapNormY) -> FMenuRect
	{
		const double Gap = LocalSize.Y * GapNormY;
		const double ItemW = (RowWidth - Gap * static_cast<double>(Count - 1)) / static_cast<double>(Count);
		const double StartX = (LocalSize.X - RowWidth) * 0.5;
		return { FVector2D(StartX + static_cast<double>(Index) * (ItemW + Gap), LocalSize.Y * TopYNorm),
			FVector2D(ItemW, LocalSize.Y * HeightNorm) };
	};

	const double ContentW = GetContentWidth(LocalSize);
	const double ActionRowW = ContentW * MainActionWidthRatio;
	const double PostRowW = FMath::Min(LocalSize.X * PostMatchMaxWidthNormX, LocalSize.Y * PostMatchWidthPerHeight);

	switch (Button)
	{
	case EButtonId::DifficultyEasy:     return MakeRowSlot(ContentW, MainDiffTopYNorm, MainDiffHeightNorm, 0, DifficultyOptionCount, OptionGapNormY);
	case EButtonId::DifficultyNormal:   return MakeRowSlot(ContentW, MainDiffTopYNorm, MainDiffHeightNorm, 1, DifficultyOptionCount, OptionGapNormY);
	case EButtonId::DifficultyHard:     return MakeRowSlot(ContentW, MainDiffTopYNorm, MainDiffHeightNorm, 2, DifficultyOptionCount, OptionGapNormY);
	case EButtonId::DifficultyVeryHard: return MakeRowSlot(ContentW, MainDiffTopYNorm, MainDiffHeightNorm, 3, DifficultyOptionCount, OptionGapNormY);
	case EButtonId::Play:               return MakeRowSlot(ActionRowW, MainPlayTopYNorm, MainPlayHeightNorm, 0, 1, 0.0);
	case EButtonId::Settings:           return MakeRowSlot(ActionRowW, MainSubRowTopYNorm, MainSubRowHeightNorm, 0, MainSubButtonCount, MainSubGapNormY);
	case EButtonId::Controls:           return MakeRowSlot(ActionRowW, MainSubRowTopYNorm, MainSubRowHeightNorm, 1, MainSubButtonCount, MainSubGapNormY);
	case EButtonId::GraphicsLow:        return MakeRowSlot(ContentW, GfxRowTopYNorm, GfxRowHeightNorm, 0, GraphicsOptionCount, OptionGapNormY);
	case EButtonId::GraphicsMedium:     return MakeRowSlot(ContentW, GfxRowTopYNorm, GfxRowHeightNorm, 1, GraphicsOptionCount, OptionGapNormY);
	case EButtonId::GraphicsHigh:       return MakeRowSlot(ContentW, GfxRowTopYNorm, GfxRowHeightNorm, 2, GraphicsOptionCount, OptionGapNormY);
	case EButtonId::Back:               return MakeRowSlot(ContentW * SettingsBackWidthRatio, SettingsBackTopYNorm, SettingsBackHeightNorm, 0, 1, 0.0);
	case EButtonId::PlayAgain:          return MakeRowSlot(PostRowW, PostMatchTopYNorm, PostMatchHeightNorm, 0, PostMatchButtonCount, PostMatchGapNormY);
	case EButtonId::Menu:               return MakeRowSlot(PostRowW, PostMatchTopYNorm, PostMatchHeightNorm, 1, PostMatchButtonCount, PostMatchGapNormY);
	default:                            return FMenuRect();
	}
}

UCedarMainMenu::FMenuRect UCedarMainMenu::GetSliderRect(ESliderId Slider, const FVector2D& LocalSize) const
{
	const double ContentW = GetContentWidth(LocalSize);
	const double LeftX = (LocalSize.X - ContentW) * 0.5;
	const double TopYNorm = (Slider == ESliderId::LookSensitivity) ? SensSliderTopYNorm : AimSliderTopYNorm;
	return { FVector2D(LeftX, LocalSize.Y * TopYNorm), FVector2D(ContentW, LocalSize.Y * SliderHitHeightNorm) };
}

UCedarMainMenu::EButtonId UCedarMainMenu::HitTestButton(const FVector2D& LocalPos, const FVector2D& LocalSize) const
{
	static constexpr EButtonId MainButtons[] = {
		EButtonId::DifficultyEasy, EButtonId::DifficultyNormal, EButtonId::DifficultyHard, EButtonId::DifficultyVeryHard,
		EButtonId::Play, EButtonId::Settings, EButtonId::Controls
	};
	static constexpr EButtonId SettingsButtons[] = {
		EButtonId::GraphicsLow, EButtonId::GraphicsMedium, EButtonId::GraphicsHigh, EButtonId::Back
	};
	static constexpr EButtonId PostMatchButtons[] = {
		EButtonId::PlayAgain, EButtonId::Menu
	};

	const EButtonId* Candidates = nullptr;
	int32 Count = 0;
	if (ActivePage == EPage::Main)
	{
		Candidates = MainButtons;
		Count = static_cast<int32>(UE_ARRAY_COUNT(MainButtons));
	}
	else if (ActivePage == EPage::Settings)
	{
		Candidates = SettingsButtons;
		Count = static_cast<int32>(UE_ARRAY_COUNT(SettingsButtons));
	}
	else if (ActivePage == EPage::PostMatch)
	{
		Candidates = PostMatchButtons;
		Count = static_cast<int32>(UE_ARRAY_COUNT(PostMatchButtons));
	}

	for (int32 Index = 0; Index < Count; ++Index)
	{
		const FMenuRect Rect = GetButtonRect(Candidates[Index], LocalSize);
		if (IsPointInRect(LocalPos, Rect.Pos, Rect.Size))
		{
			return Candidates[Index];
		}
	}
	return EButtonId::None;
}

UCedarMainMenu::ESliderId UCedarMainMenu::HitTestSlider(const FVector2D& LocalPos, const FVector2D& LocalSize) const
{
	if (ActivePage != EPage::Settings)
	{
		return ESliderId::None;
	}
	static constexpr ESliderId Sliders[] = { ESliderId::LookSensitivity, ESliderId::AimAssist };
	for (const ESliderId Slider : Sliders)
	{
		const FMenuRect Rect = GetSliderRect(Slider, LocalSize);
		if (IsPointInRect(LocalPos, Rect.Pos, Rect.Size))
		{
			return Slider;
		}
	}
	return ESliderId::None;
}

bool UCedarMainMenu::IsPointOverControl(const FVector2D& LocalPos, const FVector2D& LocalSize) const
{
	if (!IsValidLocalSize(LocalSize))
	{
		return false;
	}
	return HitTestSlider(LocalPos, LocalSize) != ESliderId::None
		|| HitTestButton(LocalPos, LocalSize) != EButtonId::None;
}

bool UCedarMainMenu::HandlePointerDown(int32 PointerIndex, const FVector2D& LocalPos, const FVector2D& LocalSize)
{
	if (!IsShowingMenu() || !IsValidLocalSize(LocalSize))
	{
		return false;
	}
	// Only one finger drives the menu at a time so accidental second touches cannot hijack a slider or tap.
	if (ActivePointerIndex != INDEX_NONE && ActivePointerIndex != PointerIndex)
	{
		return false;
	}

	const ESliderId HitSlider = HitTestSlider(LocalPos, LocalSize);
	if (HitSlider != ESliderId::None)
	{
		ActivePointerIndex = PointerIndex;
		ActiveSlider = HitSlider;
		PressedButton = EButtonId::None;
		bPressedButtonHovered = false;
		UpdateSliderFromX(HitSlider, LocalPos.X, LocalSize);
		return true;
	}

	const EButtonId HitButton = HitTestButton(LocalPos, LocalSize);
	if (HitButton != EButtonId::None)
	{
		ActivePointerIndex = PointerIndex;
		PressedButton = HitButton;
		bPressedButtonHovered = true;
		ActiveSlider = ESliderId::None;
		return true;
	}
	return false;
}

bool UCedarMainMenu::HandlePointerMove(int32 PointerIndex, const FVector2D& LocalPos, const FVector2D& LocalSize)
{
	if (PointerIndex != ActivePointerIndex || !IsValidLocalSize(LocalSize))
	{
		return false;
	}
	if (ActiveSlider != ESliderId::None)
	{
		UpdateSliderFromX(ActiveSlider, LocalPos.X, LocalSize);
		return true;
	}
	if (PressedButton != EButtonId::None)
	{
		bPressedButtonHovered = (HitTestButton(LocalPos, LocalSize) == PressedButton);
		return true;
	}
	return false;
}

bool UCedarMainMenu::HandlePointerUp(int32 PointerIndex, const FVector2D& LocalPos,
	const FVector2D& LocalSize, bool bAllowTrigger)
{
	if (PointerIndex != ActivePointerIndex)
	{
		return false;
	}
	const EButtonId ReleasedButton = PressedButton;
	const ESliderId ReleasedSlider = ActiveSlider;
	ResetInteractionState();

	if (!bAllowTrigger || !IsValidLocalSize(LocalSize))
	{
		return true;
	}
	if (ReleasedSlider != ESliderId::None)
	{
		UpdateSliderFromX(ReleasedSlider, LocalPos.X, LocalSize);
	}
	else if (ReleasedButton != EButtonId::None && HitTestButton(LocalPos, LocalSize) == ReleasedButton)
	{
		ActivateButton(ReleasedButton);
	}
	return true;
}

void UCedarMainMenu::UpdateSliderFromX(ESliderId Slider, double LocalX, const FVector2D& LocalSize)
{
	const FMenuRect Rect = GetSliderRect(Slider, LocalSize);
	const double ThumbRadius = LocalSize.Y * SliderThumbDiameterNorm * 0.5;
	const double MinX = Rect.Pos.X + ThumbRadius;
	const double MaxX = Rect.Pos.X + Rect.Size.X - ThumbRadius;
	const double Span = FMath::Max(MaxX - MinX, 1.0);
	const float Alpha = static_cast<float>(FMath::Clamp((LocalX - MinX) / Span, 0.0, 1.0));

	if (Slider == ESliderId::LookSensitivity)
	{
		const float Raw = FMath::Lerp(UCedarSettingsSave::MinSensitivity, UCedarSettingsSave::MaxSensitivity, Alpha);
		const float Next = QuantizeAndClamp(Raw, SensitivityQuantizeScale,
			UCedarSettingsSave::MinSensitivity, UCedarSettingsSave::MaxSensitivity);
		if (!FMath::IsNearlyEqual(Next, Settings.LookSensitivity, ValueChangeEpsilon))
		{
			Settings.LookSensitivity = Next;
			ApplySettingsToHost();
		}
	}
	else if (Slider == ESliderId::AimAssist)
	{
		const float Raw = FMath::Lerp(UCedarSettingsSave::MinAimAssist, UCedarSettingsSave::MaxAimAssist, Alpha);
		const float Next = QuantizeAndClamp(Raw, AimAssistQuantizeScale,
			UCedarSettingsSave::MinAimAssist, UCedarSettingsSave::MaxAimAssist);
		if (!FMath::IsNearlyEqual(Next, Settings.AimAssist, ValueChangeEpsilon))
		{
			Settings.AimAssist = Next;
			ApplySettingsToHost();
		}
	}
}

void UCedarMainMenu::ActivateButton(EButtonId Button)
{
	switch (Button)
	{
	case EButtonId::DifficultyEasy:     Settings.Difficulty = ECedarDifficulty::Easy; break;
	case EButtonId::DifficultyNormal:   Settings.Difficulty = ECedarDifficulty::Normal; break;
	case EButtonId::DifficultyHard:     Settings.Difficulty = ECedarDifficulty::Hard; break;
	case EButtonId::DifficultyVeryHard: Settings.Difficulty = ECedarDifficulty::VeryHard; break;
	case EButtonId::Play:
		if (ICedarMenuHost* Host = GetMenuHost())
		{
			Host->MenuApplySettings(Settings);
			Host->MenuStartMatch(Settings.Difficulty);
		}
		break;
	case EButtonId::Settings:
		ActivePage = EPage::Settings;
		break;
	case EButtonId::Controls:
		if (ICedarMenuHost* Host = GetMenuHost())
		{
			Host->MenuOpenControlsEditor();
		}
		break;
	case EButtonId::GraphicsLow:    Settings.Graphics = ECedarGraphicsQuality::Low; ApplySettingsToHost(); break;
	case EButtonId::GraphicsMedium: Settings.Graphics = ECedarGraphicsQuality::Medium; ApplySettingsToHost(); break;
	case EButtonId::GraphicsHigh:   Settings.Graphics = ECedarGraphicsQuality::High; ApplySettingsToHost(); break;
	case EButtonId::Back:
		ActivePage = EPage::Main;
		break;
	case EButtonId::PlayAgain:
		if (ICedarMenuHost* Host = GetMenuHost())
		{
			Host->MenuStartMatch(Settings.Difficulty);
		}
		break;
	case EButtonId::Menu:
		if (ICedarMenuHost* Host = GetMenuHost())
		{
			Host->MenuReturnToMain();
		}
		break;
	default:
		break;
	}
}

bool UCedarMainMenu::IsButtonSelected(EButtonId Button) const
{
	switch (Button)
	{
	case EButtonId::DifficultyEasy:     return Settings.Difficulty == ECedarDifficulty::Easy;
	case EButtonId::DifficultyNormal:   return Settings.Difficulty == ECedarDifficulty::Normal;
	case EButtonId::DifficultyHard:     return Settings.Difficulty == ECedarDifficulty::Hard;
	case EButtonId::DifficultyVeryHard: return Settings.Difficulty == ECedarDifficulty::VeryHard;
	case EButtonId::GraphicsLow:        return Settings.Graphics == ECedarGraphicsQuality::Low;
	case EButtonId::GraphicsMedium:     return Settings.Graphics == ECedarGraphicsQuality::Medium;
	case EButtonId::GraphicsHigh:       return Settings.Graphics == ECedarGraphicsQuality::High;
	default:                            return false;
	}
}

bool UCedarMainMenu::IsButtonPressed(EButtonId Button) const
{
	return PressedButton == Button && bPressedButtonHovered;
}

int32 UCedarMainMenu::DrawMainPage(const FGeometry& Geom, FSlateWindowElementList& OutDrawElements, int32 LayerId) const
{
	const FVector2D LocalSize = Geom.GetLocalSize();
	const double CenterX = LocalSize.X * 0.5;
	const float MaxTextW = static_cast<float>(GetContentWidth(LocalSize));

	int32 Layer = DrawBackdropAndPanel(Geom, OutDrawElements, LayerId);
	DrawAlignedText(FString(TEXT("CEDAR LODGE")), FVector2D(CenterX, LocalSize.Y * MainTitleCenterYNorm),
		ETextAlign::Center, MaxTextW, ScaleFontSize(TitleFontSize1080, LocalSize), TextWhite.ToLinear(),
		Geom, OutDrawElements, Layer);
	DrawAlignedText(FString(TEXT("5v5 TEAM DEATHMATCH")), FVector2D(CenterX, LocalSize.Y * MainSubtitleCenterYNorm),
		ETextAlign::Center, MaxTextW, ScaleFontSize(SubtitleFontSize1080, LocalSize), AccentAlphaBlue.ToLinear(),
		Geom, OutDrawElements, Layer);
	Layer = DrawDivider(MainDividerCenterYNorm, MainDividerWidthRatio, Geom, OutDrawElements, Layer + 1);

	DrawAlignedText(FString(TEXT("DIFFICULTY")), FVector2D(CenterX, LocalSize.Y * MainDiffLabelCenterYNorm),
		ETextAlign::Center, MaxTextW, ScaleFontSize(SectionLabelFontSize1080, LocalSize), TextMutedWhite.ToLinear(),
		Geom, OutDrawElements, Layer);
	++Layer;

	Layer = DrawButton(EButtonId::DifficultyEasy, TEXT("EASY"), false, ButtonFontSize1080, Geom, OutDrawElements, Layer);
	Layer = DrawButton(EButtonId::DifficultyNormal, TEXT("NORMAL"), false, ButtonFontSize1080, Geom, OutDrawElements, Layer);
	Layer = DrawButton(EButtonId::DifficultyHard, TEXT("HARD"), false, ButtonFontSize1080, Geom, OutDrawElements, Layer);
	Layer = DrawButton(EButtonId::DifficultyVeryHard, TEXT("VERY HARD"), false, ButtonFontSize1080, Geom, OutDrawElements, Layer);
	Layer = DrawButton(EButtonId::Play, TEXT("PLAY"), true, PlayButtonFontSize1080, Geom, OutDrawElements, Layer);
	Layer = DrawButton(EButtonId::Settings, TEXT("SETTINGS"), false, ButtonFontSize1080, Geom, OutDrawElements, Layer);
	Layer = DrawButton(EButtonId::Controls, TEXT("CONTROLS"), false, ButtonFontSize1080, Geom, OutDrawElements, Layer);
	return Layer;
}

int32 UCedarMainMenu::DrawSettingsPage(const FGeometry& Geom, FSlateWindowElementList& OutDrawElements, int32 LayerId) const
{
	const FVector2D LocalSize = Geom.GetLocalSize();
	const double ContentW = GetContentWidth(LocalSize);
	const double LeftX = (LocalSize.X - ContentW) * 0.5;
	const float MaxTextW = static_cast<float>(ContentW);

	int32 Layer = DrawBackdropAndPanel(Geom, OutDrawElements, LayerId);
	DrawAlignedText(FString(TEXT("SETTINGS")), FVector2D(LocalSize.X * 0.5, LocalSize.Y * SettingsHeaderCenterYNorm),
		ETextAlign::Center, MaxTextW, ScaleFontSize(HeaderFontSize1080, LocalSize), TextWhite.ToLinear(),
		Geom, OutDrawElements, Layer);
	Layer = DrawDivider(SettingsDividerCenterYNorm, SettingsDividerWidthRatio, Geom, OutDrawElements, Layer + 1);

	const float SensRange = UCedarSettingsSave::MaxSensitivity - UCedarSettingsSave::MinSensitivity;
	const float SensFraction = (Settings.LookSensitivity - UCedarSettingsSave::MinSensitivity) / SensRange;
	const FString SensText = FString::Printf(TEXT("%.1f"), Settings.LookSensitivity);
	Layer = DrawSlider(ESliderId::LookSensitivity, TEXT("LOOK SENSITIVITY"), SensText, SensFraction,
		SensLabelCenterYNorm, Geom, OutDrawElements, Layer);

	const float AimRange = UCedarSettingsSave::MaxAimAssist - UCedarSettingsSave::MinAimAssist;
	const float AimFraction = (Settings.AimAssist - UCedarSettingsSave::MinAimAssist) / AimRange;
	const FString AimText = FString::Printf(TEXT("%d%%"), FMath::RoundToInt(Settings.AimAssist * PercentMultiplier));
	Layer = DrawSlider(ESliderId::AimAssist, TEXT("AIM ASSIST"), AimText, AimFraction,
		AimLabelCenterYNorm, Geom, OutDrawElements, Layer);

	DrawAlignedText(FString(TEXT("GRAPHICS")), FVector2D(LeftX, LocalSize.Y * GfxLabelCenterYNorm),
		ETextAlign::Left, MaxTextW, ScaleFontSize(SectionLabelFontSize1080, LocalSize), TextMutedWhite.ToLinear(),
		Geom, OutDrawElements, Layer);
	++Layer;

	Layer = DrawButton(EButtonId::GraphicsLow, TEXT("LOW"), false, ButtonFontSize1080, Geom, OutDrawElements, Layer);
	Layer = DrawButton(EButtonId::GraphicsMedium, TEXT("MEDIUM"), false, ButtonFontSize1080, Geom, OutDrawElements, Layer);
	Layer = DrawButton(EButtonId::GraphicsHigh, TEXT("HIGH"), false, ButtonFontSize1080, Geom, OutDrawElements, Layer);
	Layer = DrawButton(EButtonId::Back, TEXT("BACK"), false, PostMatchFontSize1080, Geom, OutDrawElements, Layer);
	return Layer;
}

int32 UCedarMainMenu::DrawPostMatchPage(const FGeometry& Geom, FSlateWindowElementList& OutDrawElements, int32 LayerId) const
{
	// No backdrop or centre panel here so ACedarHUD's post-match scoreboard stays unobstructed in the middle.
	int32 Layer = DrawButton(EButtonId::PlayAgain, TEXT("PLAY AGAIN"), true, PostMatchFontSize1080, Geom, OutDrawElements, LayerId);
	Layer = DrawButton(EButtonId::Menu, TEXT("MENU"), false, PostMatchFontSize1080, Geom, OutDrawElements, Layer);
	return Layer;
}

int32 UCedarMainMenu::DrawBackdropAndPanel(const FGeometry& Geom, FSlateWindowElementList& OutDrawElements, int32 LayerId) const
{
	const FVector2D LocalSize = Geom.GetLocalSize();
	const FMenuRect FullScreen{ FVector2D::ZeroVector, LocalSize };
	DrawBox(FullScreen, BackdropBrush, FillBackdrop.ToLinear(), Geom, OutDrawElements, LayerId);
	DrawBox(GetPanelRect(LocalSize), PanelBrush, FillPanel.ToLinear(), Geom, OutDrawElements, LayerId + 1);
	return LayerId + 2;
}

int32 UCedarMainMenu::DrawDivider(double CenterYNorm, double WidthRatio, const FGeometry& Geom,
	FSlateWindowElementList& OutDrawElements, int32 LayerId) const
{
	const FVector2D LocalSize = Geom.GetLocalSize();
	const double LineW = GetContentWidth(LocalSize) * WidthRatio;
	const double LineH = FMath::Max(LocalSize.Y * DividerHeightNorm, 1.0);
	const FMenuRect LineRect{
		FVector2D((LocalSize.X - LineW) * 0.5, LocalSize.Y * CenterYNorm - LineH * 0.5),
		FVector2D(LineW, LineH)
	};
	DrawBox(LineRect, BackdropBrush, AccentAlphaBlue.ToLinear(DividerAlpha), Geom, OutDrawElements, LayerId);
	return LayerId + 1;
}

int32 UCedarMainMenu::DrawButton(EButtonId Button, const TCHAR* Label, bool bPrimaryAccent, float BaseFontSize,
	const FGeometry& Geom, FSlateWindowElementList& OutDrawElements, int32 LayerId) const
{
	const FVector2D LocalSize = Geom.GetLocalSize();
	const FMenuRect Rect = GetButtonRect(Button, LocalSize);
	const bool bSelected = IsButtonSelected(Button);
	const bool bPressed = IsButtonPressed(Button);

	const FSlateBrush& Brush = (bSelected || bPressed)
		? static_cast<const FSlateBrush&>(SelectedBrush)
		: (bPrimaryAccent ? static_cast<const FSlateBrush&>(AccentButtonBrush) : static_cast<const FSlateBrush&>(ButtonBrush));

	FLinearColor Fill;
	if (bPrimaryAccent)
	{
		Fill = bPressed ? FillPrimaryPressed.ToLinear() : FillPrimaryNormal.ToLinear();
	}
	else if (bSelected)
	{
		Fill = bPressed ? FillSelectedPressed.ToLinear() : FillSelectedNormal.ToLinear();
	}
	else
	{
		Fill = bPressed ? FillSecondaryPressed.ToLinear() : FillSecondaryNormal.ToLinear();
	}

	DrawBox(Rect, Brush, Fill, Geom, OutDrawElements, LayerId);

	const FLinearColor LabelColor = (bPrimaryAccent || bSelected || bPressed)
		? TextWhite.ToLinear()
		: TextMutedWhite.ToLinear();
	const FVector2D Center = Rect.Pos + Rect.Size * 0.5;
	DrawAlignedText(FString(Label), Center, ETextAlign::Center,
		static_cast<float>(Rect.Size.X) * ButtonLabelMaxWidthRatio, ScaleFontSize(BaseFontSize, LocalSize),
		LabelColor, Geom, OutDrawElements, LayerId + 1);
	return LayerId + 2;
}

int32 UCedarMainMenu::DrawSlider(ESliderId Slider, const TCHAR* Label, const FString& ValueText, float Fraction,
	double LabelCenterYNorm, const FGeometry& Geom, FSlateWindowElementList& OutDrawElements, int32 LayerId) const
{
	const FVector2D LocalSize = Geom.GetLocalSize();
	const FMenuRect Rect = GetSliderRect(Slider, LocalSize);
	const float LabelFontSize = ScaleFontSize(SectionLabelFontSize1080, LocalSize);
	const double LabelY = LocalSize.Y * LabelCenterYNorm;

	DrawAlignedText(FString(Label), FVector2D(Rect.Pos.X, LabelY), ETextAlign::Left,
		static_cast<float>(Rect.Size.X) * SliderLabelMaxWidthRatio, LabelFontSize, TextMutedWhite.ToLinear(),
		Geom, OutDrawElements, LayerId);
	DrawAlignedText(ValueText, FVector2D(Rect.Pos.X + Rect.Size.X, LabelY), ETextAlign::Right,
		static_cast<float>(Rect.Size.X) * SliderValueMaxWidthRatio, LabelFontSize, AccentAlphaBlue.ToLinear(),
		Geom, OutDrawElements, LayerId);

	const double TrackH = LocalSize.Y * SliderTrackHeightNorm;
	const double TrackY = Rect.Pos.Y + (Rect.Size.Y - TrackH) * 0.5;
	const FMenuRect TrackRect{ FVector2D(Rect.Pos.X, TrackY), FVector2D(Rect.Size.X, TrackH) };
	DrawBox(TrackRect, SliderTrackBrush, FillSliderTrack.ToLinear(), Geom, OutDrawElements, LayerId);

	const double ThumbDiameter = LocalSize.Y * SliderThumbDiameterNorm;
	const double ThumbRadius = ThumbDiameter * 0.5;
	const float Clamped = FMath::Clamp(Fraction, 0.f, 1.f);
	const double ThumbCenterX = FMath::Lerp(Rect.Pos.X + ThumbRadius, Rect.Pos.X + Rect.Size.X - ThumbRadius,
		static_cast<double>(Clamped));

	if (Clamped > KINDA_SMALL_NUMBER)
	{
		const FMenuRect FillRect{ FVector2D(Rect.Pos.X, TrackY), FVector2D(ThumbCenterX - Rect.Pos.X, TrackH) };
		DrawBox(FillRect, SliderFillBrush, AccentAlphaBlue.ToLinear(), Geom, OutDrawElements, LayerId + 1);
	}

	const bool bDragging = (ActiveSlider == Slider);
	const FSlateBrush& ThumbBrush = bDragging
		? static_cast<const FSlateBrush&>(SliderThumbActiveBrush)
		: static_cast<const FSlateBrush&>(SliderThumbBrush);
	const FLinearColor ThumbFill = bDragging ? FillSliderThumbActive.ToLinear() : FillSliderThumb.ToLinear();
	const FMenuRect ThumbRect{
		FVector2D(ThumbCenterX - ThumbRadius, Rect.Pos.Y + Rect.Size.Y * 0.5 - ThumbRadius),
		FVector2D(ThumbDiameter, ThumbDiameter)
	};
	DrawBox(ThumbRect, ThumbBrush, ThumbFill, Geom, OutDrawElements, LayerId + 2);
	return LayerId + 3;
}

void UCedarMainMenu::DrawBox(const FMenuRect& Rect, const FSlateBrush& Brush, const FLinearColor& Fill,
	const FGeometry& Geom, FSlateWindowElementList& OutDrawElements, int32 LayerId) const
{
	FSlateDrawElement::MakeBox(
		OutDrawElements,
		LayerId,
		Geom.ToPaintGeometry(FVector2f(Rect.Size), FSlateLayoutTransform(FVector2f(Rect.Pos))),
		&Brush,
		ESlateDrawEffect::None,
		Fill);
}

void UCedarMainMenu::DrawAlignedText(const FString& Text, const FVector2D& Anchor, ETextAlign Align,
	float MaxWidth, float PreferredFontSize, const FLinearColor& Color, const FGeometry& Geom,
	FSlateWindowElementList& OutDrawElements, int32 LayerId) const
{
	float FontSize = FMath::Clamp(PreferredFontSize, MinFontSize, MaxFontSize);
	FSlateFontInfo FontInfo = FCoreStyle::GetDefaultFontStyle("Bold", FontSize);
	FVector2D TextSize = MeasureSlateText(Text, FontInfo);

	// Shrink long labels on narrow viewports so text never clips outside its button or panel.
	if (MaxWidth > MinLabelFitWidthPx && TextSize.X > static_cast<double>(MaxWidth))
	{
		const float FitScale = MaxWidth / static_cast<float>(TextSize.X);
		FontSize = FMath::Max(MinFontSize, FontSize * FitScale);
		FontInfo = FCoreStyle::GetDefaultFontStyle("Bold", FontSize);
		TextSize = MeasureSlateText(Text, FontInfo);
	}

	double TextX = Anchor.X;
	if (Align == ETextAlign::Center)
	{
		TextX = Anchor.X - TextSize.X * 0.5;
	}
	else if (Align == ETextAlign::Right)
	{
		TextX = Anchor.X - TextSize.X;
	}
	const FVector2D TextPos(TextX, Anchor.Y - TextSize.Y * 0.5);

	FSlateDrawElement::MakeText(
		OutDrawElements,
		LayerId,
		Geom.ToPaintGeometry(FVector2f(TextSize), FSlateLayoutTransform(FVector2f(TextPos))),
		Text,
		FontInfo,
		ESlateDrawEffect::None,
		Color);
}
