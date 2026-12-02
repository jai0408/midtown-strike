#pragma once

#include "CoreMinimal.h"
#include "Blueprint/UserWidget.h"
#include "Brushes/SlateRoundedBoxBrush.h"
#include "CedarMenuHost.h"
#include "CedarMainMenu.generated.h"

/**
 * Pure-C++ touch- and mouse-friendly main menu, settings screen, and post-match overlay.
 * Draws all panels, buttons, and sliders in NativePaint using normalized coordinates so
 * the layout scales cleanly from 1280x720 desktop windows to 2340x1080 phones.
 */
UCLASS()
class CEDARLODGE_API UCedarMainMenu : public UUserWidget
{
	GENERATED_BODY()

public:
	explicit UCedarMainMenu(const FObjectInitializer& ObjectInitializer);

	UFUNCTION(BlueprintCallable, Category = "Cedar|Menu")
	void ShowMain();

	UFUNCTION(BlueprintCallable, Category = "Cedar|Menu")
	void ShowPostMatch();

	UFUNCTION(BlueprintCallable, Category = "Cedar|Menu")
	void HideMenu();

	UFUNCTION(BlueprintCallable, BlueprintPure, Category = "Cedar|Menu")
	bool IsShowingMenu() const;

protected:
	virtual void NativeConstruct() override;
	virtual void NativeDestruct() override;
	virtual int32 NativePaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry,
		const FSlateRect& MyCullingRect, FSlateWindowElementList& OutDrawElements, int32 LayerId,
		const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;

	virtual FReply NativeOnTouchStarted(const FGeometry& InGeometry, const FPointerEvent& InGestureEvent) override;
	virtual FReply NativeOnTouchMoved(const FGeometry& InGeometry, const FPointerEvent& InGestureEvent) override;
	virtual FReply NativeOnTouchEnded(const FGeometry& InGeometry, const FPointerEvent& InGestureEvent) override;

	// Left mouse maps to pointer index 0 so the menu works identically on Mac and Android.
	virtual FReply NativeOnMouseButtonDown(const FGeometry& InGeometry, const FPointerEvent& InMouseEvent) override;
	virtual FReply NativeOnMouseMove(const FGeometry& InGeometry, const FPointerEvent& InMouseEvent) override;
	virtual FReply NativeOnMouseButtonUp(const FGeometry& InGeometry, const FPointerEvent& InMouseEvent) override;
	virtual void NativeOnMouseCaptureLost(const FCaptureLostEvent& CaptureLostEvent) override;

private:
	enum class EPage : uint8
	{
		None,
		Main,
		Settings,
		PostMatch
	};

	enum class EButtonId : uint8
	{
		None,
		DifficultyEasy,
		DifficultyNormal,
		DifficultyHard,
		DifficultyVeryHard,
		Play,
		Settings,
		Controls,
		GraphicsLow,
		GraphicsMedium,
		GraphicsHigh,
		Back,
		PlayAgain,
		Menu
	};

	enum class ESliderId : uint8
	{
		None,
		LookSensitivity,
		AimAssist
	};

	enum class ETextAlign : uint8
	{
		Left,
		Center,
		Right
	};

	struct FMenuRect
	{
		FVector2D Pos = FVector2D::ZeroVector;
		FVector2D Size = FVector2D::ZeroVector;
	};

	// Host & state helpers
	ICedarMenuHost* GetMenuHost() const;
	void RefreshSettingsFromHost();
	void ApplySettingsToHost() const;
	void ResetInteractionState();
	bool IsFullScreenPage() const;

	// Layout & hit-testing helpers (shared between NativePaint and input so visuals match hit boxes)
	double GetContentWidth(const FVector2D& LocalSize) const;
	FMenuRect GetPanelRect(const FVector2D& LocalSize) const;
	FMenuRect GetButtonRect(EButtonId Button, const FVector2D& LocalSize) const;
	FMenuRect GetSliderRect(ESliderId Slider, const FVector2D& LocalSize) const;
	EButtonId HitTestButton(const FVector2D& LocalPos, const FVector2D& LocalSize) const;
	ESliderId HitTestSlider(const FVector2D& LocalPos, const FVector2D& LocalSize) const;
	bool IsPointOverControl(const FVector2D& LocalPos, const FVector2D& LocalSize) const;

	// Shared pointer routing for touch and desktop mouse
	bool HandlePointerDown(int32 PointerIndex, const FVector2D& LocalPos, const FVector2D& LocalSize);
	bool HandlePointerMove(int32 PointerIndex, const FVector2D& LocalPos, const FVector2D& LocalSize);
	bool HandlePointerUp(int32 PointerIndex, const FVector2D& LocalPos, const FVector2D& LocalSize, bool bAllowTrigger);
	void UpdateSliderFromX(ESliderId Slider, double LocalX, const FVector2D& LocalSize);
	void ActivateButton(EButtonId Button);
	bool IsButtonSelected(EButtonId Button) const;
	bool IsButtonPressed(EButtonId Button) const;

	// Slate drawing helpers
	int32 DrawMainPage(const FGeometry& Geom, FSlateWindowElementList& OutDrawElements, int32 LayerId) const;
	int32 DrawSettingsPage(const FGeometry& Geom, FSlateWindowElementList& OutDrawElements, int32 LayerId) const;
	int32 DrawPostMatchPage(const FGeometry& Geom, FSlateWindowElementList& OutDrawElements, int32 LayerId) const;
	int32 DrawBackdropAndPanel(const FGeometry& Geom, FSlateWindowElementList& OutDrawElements, int32 LayerId) const;
	int32 DrawDivider(double CenterYNorm, double WidthRatio, const FGeometry& Geom,
		FSlateWindowElementList& OutDrawElements, int32 LayerId) const;
	int32 DrawButton(EButtonId Button, const TCHAR* Label, bool bPrimaryAccent, float BaseFontSize,
		const FGeometry& Geom, FSlateWindowElementList& OutDrawElements, int32 LayerId) const;
	int32 DrawSlider(ESliderId Slider, const TCHAR* Label, const FString& ValueText, float Fraction,
		double LabelCenterYNorm, const FGeometry& Geom, FSlateWindowElementList& OutDrawElements, int32 LayerId) const;
	void DrawBox(const FMenuRect& Rect, const FSlateBrush& Brush, const FLinearColor& Fill,
		const FGeometry& Geom, FSlateWindowElementList& OutDrawElements, int32 LayerId) const;
	void DrawAlignedText(const FString& Text, const FVector2D& Anchor, ETextAlign Align, float MaxWidth,
		float PreferredFontSize, const FLinearColor& Color, const FGeometry& Geom,
		FSlateWindowElementList& OutDrawElements, int32 LayerId) const;

	EPage ActivePage = EPage::None;
	FCedarPlayerSettings Settings;

	// Active single-pointer interaction state
	int32 ActivePointerIndex = INDEX_NONE;
	EButtonId PressedButton = EButtonId::None;
	bool bPressedButtonHovered = false;
	ESliderId ActiveSlider = ESliderId::None;
	bool bMousePointerActive = false;

	// Owned brushes reused in NativePaint; default member initializers are required by UHT's vtable-helper constructor.
	FSlateRoundedBoxBrush BackdropBrush{ FLinearColor::White, 0.f };
	FSlateRoundedBoxBrush PanelBrush{ FLinearColor::White, 0.f };
	FSlateRoundedBoxBrush ButtonBrush{ FLinearColor::White, 0.f };
	FSlateRoundedBoxBrush AccentButtonBrush{ FLinearColor::White, 0.f };
	FSlateRoundedBoxBrush SelectedBrush{ FLinearColor::White, 0.f };
	FSlateRoundedBoxBrush SliderTrackBrush{ FLinearColor::White, 0.f };
	FSlateRoundedBoxBrush SliderFillBrush{ FLinearColor::White, 0.f };
	FSlateRoundedBoxBrush SliderThumbBrush{ FLinearColor::White, 0.f };
	FSlateRoundedBoxBrush SliderThumbActiveBrush{ FLinearColor::White, 0.f };
};
