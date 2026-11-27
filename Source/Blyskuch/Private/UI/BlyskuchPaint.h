#pragma once

#include "CoreMinimal.h"
#include "Fonts/SlateFontInfo.h"
#include "Layout/Geometry.h"
#include "Math/RandomStream.h"
#include "Styling/SlateBrush.h"

class FSlateWindowElementList;

/** Brushes for every texture the front end uses (filled by the menu controller). */
struct FBlyskuchLoadingArt;

struct FBlyskuchUIAssets
{
	enum EArt : int32 { ArtLobby, ArtStory, ArtMultiplayer, ArtMap, ArtCount };

	FSlateBrush XColliderLogo;
	FSlateBrush GameLogo;
	FSlateBrush SkyDark;
	FSlateBrush SkyLit;
	FSlateBrush Glow;
	FSlateBrush GradientDown;
	FSlateBrush BlurBolts[3];
	FSlateBrush Art[ArtCount];
	/** the intro film (a media texture), valid when Content/Movies/Intro.mp4 exists */
	FSlateBrush IntroMovie;
	bool bIntroMovie = false;
	/** loading screen illustrations */
	TSharedPtr<FBlyskuchLoadingArt> LoadingArt;
};

/** Small immediate-mode painting toolkit on top of FSlateDrawElement. */
namespace BlyskuchPaint
{
	struct FCtx
	{
		const FGeometry& Geo;
		FSlateWindowElementList& Out;
		int32 Layer;

		int32 Next() { return ++Layer; }
	};

	const FSlateBrush* WhiteBrush();
	const FSlateBrush* RoundedBrush();

	void Box(FCtx& C, FVector2f Pos, FVector2f Size, const FLinearColor& Color, const FSlateBrush* Brush = nullptr);
	void Image(FCtx& C, const FSlateBrush& Brush, FVector2f Center, float Width, const FLinearColor& Tint);
	/** Draw an image covering the rect (like CSS object-fit: cover). Zoom >= 1 crops further. */
	void Cover(FCtx& C, const FSlateBrush& Brush, FVector2f Pos, FVector2f Size, float Zoom, FVector2f Focus, const FLinearColor& Tint);
	void Glow(FCtx& C, const FSlateBrush& GlowBrush, FVector2f Center, float Radius, const FLinearColor& Color);

	FSlateFontInfo Font(FName Typeface, float Size, int32 LetterSpacing = 0);
	FVector2f Measure(const FString& Text, const FSlateFontInfo& Font);
	void Text(FCtx& C, const FString& Text, const FSlateFontInfo& Font, FVector2f Pos, const FLinearColor& Color, bool bShadow = false);
	/** Text centred horizontally on X. Returns its size. */
	FVector2f TextCentered(FCtx& C, const FString& Text, const FSlateFontInfo& Font, float CenterX, float Y, const FLinearColor& Color, bool bShadow = false);

	void Polyline(FCtx& C, const TArray<FVector2f>& Points, const FLinearColor& Color, float Thickness);

	inline float Smooth(float E0, float E1, float X)
	{
		const float T = FMath::Clamp((X - E0) / (E1 - E0), 0.f, 1.f);
		return T * T * (3.f - 2.f * T);
	}
	/** Exponentially decaying pulse starting at At. */
	inline float Pulse(float T, float At, float Amp, float Decay)
	{
		return T < At ? 0.f : Amp * FMath::Exp(-(T - At) / Decay);
	}
	inline float EaseOutCubic(float T)
	{
		T = FMath::Clamp(T, 0.f, 1.f);
		return 1.f - FMath::Pow(1.f - T, 3.f);
	}
}

/** Procedural branching lightning bolt (midpoint displacement). */
struct FLightningBolt
{
	struct FStroke
	{
		TArray<FVector2f> Points;
		float Width = 1.f;
		int32 StartIndex = 0; // index on the main stroke where a branch forks off
	};

	TArray<FStroke> Strokes;

	void Generate(FRandomStream& R, FVector2f Start, FVector2f End, float Jag = 0.17f, int32 Detail = 7, int32 Branches = 6, float Width = 1.f);
	bool IsValid() const { return Strokes.Num() > 0; }

	/** Grow 0..1 reveals the bolt from its start; Alpha fades it. */
	void Paint(BlyskuchPaint::FCtx& C, const FSlateBrush& GlowBrush, float Grow, float Alpha, const FLinearColor& GlowColor, float Scale = 1.f) const;
};

/** Screen-space rain streaks. */
struct FRainField
{
	struct FDrop
	{
		FVector2f Pos;
		float Length;
		float Speed;
		float Alpha;
	};

	TArray<FDrop> Drops;
	FVector2f Area = FVector2f::ZeroVector;
	float Slant = 0.16f;

	void Tick(float Dt, FVector2f Size, FRandomStream& R, int32 Count = 260);
	void Paint(BlyskuchPaint::FCtx& C, FVector2f Origin, float Alpha) const;
};
