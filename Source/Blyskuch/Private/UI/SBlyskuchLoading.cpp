#include "UI/SBlyskuchLoading.h"

using namespace BlyskuchPaint;

namespace
{
	const TCHAR* Tips[] = {
		TEXT("Supercells drift to the right of the wind. Chase them from the south-east."),
		TEXT("Never park under the rain-free base: the hail falls right next to it."),
		TEXT("Count the seconds from flash to thunder. Three seconds is one kilometre."),
		TEXT("Press M for the map: click anywhere to set a route, the navigator does the rest."),
		TEXT("The radar shows where the rain is. The satellite shows where the next storm grows."),
	};
	constexpr float Period = 6.f;   // seconds per illustration
	constexpr float Fade = 1.4f;
}

void SBlyskuchLoading::Paint(FCtx& C, FVector2f Size, const FBlyskuchLoadingArt& Art, float Time, float Alpha)
{
	if (Alpha <= 0.002f)
	{
		return;
	}
	const float S = Size.Y / 1080.f;
	Box(C, FVector2f::ZeroVector, Size, FLinearColor(0, 0, 0, Alpha));

	const int32 Num = Art.Slides.Num();
	if (Num > 0)
	{
		const int32 Cycle = FMath::FloorToInt(FMath::Max(Time, 0.f) / Period);
		auto DrawSlide = [&](int32 Index, float LocalT, float A)
		{
			if (A <= 0.002f) return;
			// slow push-in, each slide drifting its own way
			const float K = FMath::Clamp(LocalT / (Period + Fade), 0.f, 1.f);
			const float Zoom = 1.03f + 0.09f * K;
			const float Dir = (Index % 2) ? 1.f : -1.f;
			const FVector2f Focus(0.5f + 0.18f * Dir * (K - 0.5f), 0.42f + 0.05f * (K - 0.5f));
			Cover(C, Art.Slides[Index % Num], FVector2f::ZeroVector, Size, Zoom, Focus, FLinearColor(1, 1, 1, A));
		};
		const float Phase = Time - Cycle * Period;
		DrawSlide(Cycle, Phase + Fade, Alpha);
		const float Next = Smooth(Period - Fade, Period, Phase);
		DrawSlide(Cycle + 1, Phase - (Period - Fade), Alpha * Next);
	}

	// darken the bottom for the logo and the tip
	const int32 Bands = 16;
	const float GH = 300.f * S;
	for (int32 i = 0; i < Bands; ++i)
	{
		const float T = float(i + 1) / Bands;
		Box(C, FVector2f(0.f, Size.Y - GH * (1.f - float(i) / Bands)), FVector2f(Size.X, GH / Bands + 1.f),
			FLinearColor(0, 0, 0, 0.62f * T * T * Alpha));
	}

	// logo, bottom left
	if (Art.Logo.GetResourceObject())
	{
		const float W = 420.f * S;
		const float H = W * Art.Logo.ImageSize.Y / FMath::Max(Art.Logo.ImageSize.X, 1.f);
		Image(C, Art.Logo, FVector2f(64.f * S + W * 0.5f, Size.Y - 60.f * S - H * 0.5f), W, FLinearColor(1, 1, 1, Alpha));
	}

	// tip, bottom centre (changes with the illustration)
	{
		const int32 Tip = FMath::FloorToInt(FMath::Max(Time, 0.f) / Period) % UE_ARRAY_COUNT(Tips);
		const float Phase = FMath::Fmod(FMath::Max(Time, 0.f), Period);
		const float TA = Smooth(0.2f, 0.9f, Phase) * (1.f - Smooth(Period - 0.6f, Period, Phase)) * Alpha;
		const FSlateFontInfo HF = Font("Bold", 13.f * S, 250);
		const FSlateFontInfo TF = Font("Regular", 17.f * S);
		TextCentered(C, TEXT("CHASER TIP"), HF, Size.X * 0.5f, Size.Y - 104.f * S, FLinearColor(1.f, 0.8f, 0.2f, TA), true);
		TextCentered(C, Tips[Tip], TF, Size.X * 0.5f, Size.Y - 80.f * S, FLinearColor(1, 1, 1, 0.92f * TA), true);
	}

	// spinner, bottom right
	{
		const FVector2f SpinC(Size.X - 70.f * S, Size.Y - 66.f * S);
		TArray<FVector2f> Pts;
		const float Start = Time * 6.f;
		for (int32 i = 0; i <= 24; ++i)
		{
			const float Ang = Start + i * (1.5f * PI / 24.f);
			Pts.Add(SpinC + FVector2f(FMath::Cos(Ang), FMath::Sin(Ang)) * 16.f * S);
		}
		Polyline(C, Pts, FLinearColor(1, 1, 1, 0.9f * Alpha), 3.f * S);
		const FSlateFontInfo LF = Font("Regular", 15.f * S, 150);
		const FString Label = TEXT("LOADING");
		const FVector2f LS = Measure(Label, LF);
		Text(C, Label, LF, FVector2f(SpinC.X - 34.f * S - LS.X, SpinC.Y - LS.Y * 0.5f), FLinearColor(1, 1, 1, 0.9f * Alpha), true);
	}
}
