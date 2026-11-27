#pragma once

#include "CoreMinimal.h"
#include "Widgets/SLeafWidget.h"
#include "UI/BlyskuchPaint.h"

/** The illustrated loading screens (Tools/intro/make_art.py: T_Load_01..05) and the game logo. */
struct FBlyskuchLoadingArt
{
	TArray<FSlateBrush> Slides;
	FSlateBrush Logo;
};

/**
 * Loading screen: full-screen illustrations that slowly push in and cross-fade, the BLYSKUCH logo, a chaser's
 * tip and a spinner. Shown when the island loads: painted by the menu while it fades out, by the movie player
 * (its own thread) during the map load and by the island HUD until the world has streamed in.
 */
class SBlyskuchLoading : public SLeafWidget
{
public:
	SLATE_BEGIN_ARGS(SBlyskuchLoading) : _StartTime(0.f) {}
		SLATE_ARGUMENT(TSharedPtr<FBlyskuchLoadingArt>, Art)
		SLATE_ARGUMENT(float, StartTime)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs)
	{
		Art = InArgs._Art;
		Time = InArgs._StartTime;
	}

	virtual void Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime) override
	{
		Time += FMath::Min(InDeltaTime, 0.1f);
	}
	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& Geo, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& Out, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override
	{
		BlyskuchPaint::FCtx C{ Geo, Out, LayerId };
		if (Art.IsValid())
		{
			Paint(C, FVector2f(Geo.GetLocalSize()), *Art, Time, 1.f);
		}
		return C.Layer;
	}
	virtual FVector2D ComputeDesiredSize(float) const override { return FVector2D(1920, 1080); }

	/** paint the loading screen (Time: seconds since it began) */
	static void Paint(BlyskuchPaint::FCtx& C, FVector2f Size, const FBlyskuchLoadingArt& Art, float Time, float Alpha);

private:
	TSharedPtr<FBlyskuchLoadingArt> Art;
	float Time = 0.f;
};
