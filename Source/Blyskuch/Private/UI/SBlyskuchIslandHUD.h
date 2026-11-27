#pragma once

#include "CoreMinimal.h"
#include "Widgets/SLeafWidget.h"
#include "UI/BlyskuchPaint.h"

class ABlyskuchIslandController;
class UTexture2D;

/**
 * Island viewer HUD: location banner, flight readout, minimap, control hints,
 * full island map with teleport markers and the pause menu.
 */
class SBlyskuchIslandHUD : public SLeafWidget
{
public:
	SLATE_BEGIN_ARGS(SBlyskuchIslandHUD) {}
		SLATE_ARGUMENT(TWeakObjectPtr<ABlyskuchIslandController>, Owner)
		SLATE_ARGUMENT(UTexture2D*, MapTexture)
		SLATE_ARGUMENT(TSharedPtr<struct FBlyskuchLoadingArt>, LoadingArt)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);

	bool HasOverlay() const { return Overlay != EOverlay::None; }
	void ShowMap();
	void ShowPause();
	/** radar / satellite / analysis screen; Scale -1 keeps the last one */
	void ShowWeather(int32 Product, int32 Scale = -1);
	void HideOverlays();
	void OnTeleported(const FString& PlaceName);

	virtual void Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime) override;
	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;
	virtual FVector2D ComputeDesiredSize(float) const override { return FVector2D(1920, 1080); }
	virtual bool SupportsKeyboardFocus() const override { return true; }
	virtual FReply OnKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent) override;
	virtual FReply OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;
	virtual FReply OnMouseMove(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;
	virtual FReply OnMouseWheel(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;

private:
	enum class EOverlay : uint8 { None, Map, Pause, Weather };
	TSharedPtr<struct FBlyskuchLoadingArt> LoadingArt;

	struct FRectF
	{
		FVector2f Pos = FVector2f::ZeroVector;
		FVector2f Size = FVector2f::ZeroVector;
		bool Contains(FVector2f P) const { return P.X >= Pos.X && P.Y >= Pos.Y && P.X <= Pos.X + Size.X && P.Y <= Pos.Y + Size.Y; }
	};

	void PaintBanner(BlyskuchPaint::FCtx& C, FVector2f Size, float S) const;
	void PaintReadout(BlyskuchPaint::FCtx& C, FVector2f Size, float S) const;
	void PaintRadar(BlyskuchPaint::FCtx& C, FVector2f Size, float S) const;
	void PaintNavigator(BlyskuchPaint::FCtx& C, FVector2f Size, float S) const;
	void PaintSpeedo(BlyskuchPaint::FCtx& C, FVector2f Size, float S) const;
	void PaintPrompt(BlyskuchPaint::FCtx& C, FVector2f Size, float S) const;
	void PaintClock(BlyskuchPaint::FCtx& C, FVector2f Size, float S) const;
	void PaintTurnIcon(BlyskuchPaint::FCtx& C, FVector2f Center, float Sz, int32 Dir, float Angle, const FLinearColor& Color) const;
	/** big map: screen point -> world (cm) */
	FVector MapToWorld(FVector2f P) const;
	void PaintMap(BlyskuchPaint::FCtx& C, FVector2f Size, float S) const;
	void PaintPause(BlyskuchPaint::FCtx& C, FVector2f Size, float S) const;
	void PaintWeatherPanel(BlyskuchPaint::FCtx& C, FVector2f Size, float S) const;
	void PaintWeather(BlyskuchPaint::FCtx& C, FVector2f Size, float S) const;
	void PaintFronts(BlyskuchPaint::FCtx& C, const class ABlyskuchWeather* W, FVector2f Pos, float MS, float WindowKm, float S, float A) const;
	void ApplyWeatherView();
	FVector2f PaintKeyChip(BlyskuchPaint::FCtx& C, const FString& Key, FVector2f Pos, float S, float Alpha) const;
	void PaintArrow(BlyskuchPaint::FCtx& C, FVector2f Center, float Yaw, float Size, const FLinearColor& Color) const;
	void ActivatePause(int32 Index);

	static FVector2f WorldToUV(const FVector& World);

	TWeakObjectPtr<ABlyskuchIslandController> Owner;
	FSlateBrush MapBrush;
	bool bHasMap = false;

	EOverlay Overlay = EOverlay::None;
	float OverlayTime = 0.f;
	float Time = 0.f;
	float WeatherPanelY = 0.f;

	// Location banner animates when the area changes.
	FString CurrentArea;
	FString CurrentSub;
	float AreaChangeTime = -10.f;
	float TeleportFlash = -10.f;

	int32 PauseIndex = 0;
	int32 HoverPlace = -1;
	int32 HoverPause = -1;

	mutable FRectF MapRect;
	mutable FVector2f MapU0 = FVector2f::ZeroVector;
	mutable float MapCrop = 1.f;
	mutable TArray<FRectF> PlaceRects;     // list entries on the map screen
	mutable TArray<FVector2f> PlaceMarkers; // marker centres on the big map
	mutable FRectF PauseButtons[3];

	// weather screen
	int32 WProduct = 0;
	int32 WScale = 0;
	mutable FSlateBrush ProductBrush;
	mutable FSlateBrush GeoBrush;
};
