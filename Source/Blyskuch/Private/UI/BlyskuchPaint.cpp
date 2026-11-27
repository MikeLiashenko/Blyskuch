#include "UI/BlyskuchPaint.h"

#include "Brushes/SlateColorBrush.h"
#include "Brushes/SlateRoundedBoxBrush.h"
#include "Fonts/FontMeasure.h"
#include "Framework/Application/SlateApplication.h"
#include "Rendering/DrawElements.h"
#include "Styling/CoreStyle.h"

namespace BlyskuchPaint
{
	const FSlateBrush* WhiteBrush()
	{
		static FSlateColorBrush Brush(FLinearColor::White);
		return &Brush;
	}

	const FSlateBrush* RoundedBrush()
	{
		static FSlateRoundedBoxBrush Brush(FLinearColor::White, 5.0f);
		return &Brush;
	}

	static FPaintGeometry Rect(const FCtx& C, FVector2f Pos, FVector2f Size)
	{
		return C.Geo.ToPaintGeometry(Size, FSlateLayoutTransform(Pos));
	}

	void Box(FCtx& C, FVector2f Pos, FVector2f Size, const FLinearColor& Color, const FSlateBrush* Brush)
	{
		if (Color.A <= 0.002f || Size.X <= 0.f || Size.Y <= 0.f)
		{
			return;
		}
		FSlateDrawElement::MakeBox(C.Out, C.Next(), Rect(C, Pos, Size), Brush ? Brush : WhiteBrush(), ESlateDrawEffect::None, Color);
	}

	void Image(FCtx& C, const FSlateBrush& Brush, FVector2f Center, float Width, const FLinearColor& Tint)
	{
		const FVector2f Img = FVector2f(Brush.ImageSize);
		if (Tint.A <= 0.002f || Img.X <= 0.f)
		{
			return;
		}
		const FVector2f Size(Width, Width * Img.Y / Img.X);
		FSlateDrawElement::MakeBox(C.Out, C.Next(), Rect(C, Center - Size * 0.5f, Size), &Brush, ESlateDrawEffect::None, Tint);
	}

	void Cover(FCtx& C, const FSlateBrush& Brush, FVector2f Pos, FVector2f Size, float Zoom, FVector2f Focus, const FLinearColor& Tint)
	{
		const FVector2f Img = FVector2f(Brush.ImageSize);
		if (Tint.A <= 0.002f || Img.X <= 0.f || Size.X <= 0.f || Size.Y <= 0.f)
		{
			return;
		}
		const float ImgAspect = Img.X / Img.Y;
		const float BoxAspect = Size.X / Size.Y;
		float UW = 1.f, VH = 1.f;
		if (BoxAspect > ImgAspect)
		{
			VH = ImgAspect / BoxAspect;
		}
		else
		{
			UW = BoxAspect / ImgAspect;
		}
		Zoom = FMath::Max(Zoom, 1.f);
		UW /= Zoom;
		VH /= Zoom;
		const float U0 = FMath::Clamp(Focus.X - UW * 0.5f, 0.f, 1.f - UW);
		const float V0 = FMath::Clamp(Focus.Y - VH * 0.5f, 0.f, 1.f - VH);
		FSlateBrush Cropped = Brush;
		Cropped.SetUVRegion(FBox2f(FVector2f(U0, V0), FVector2f(U0 + UW, V0 + VH)));
		FSlateDrawElement::MakeBox(C.Out, C.Next(), Rect(C, Pos, Size), &Cropped, ESlateDrawEffect::None, Tint);
	}

	void Glow(FCtx& C, const FSlateBrush& GlowBrush, FVector2f Center, float Radius, const FLinearColor& Color)
	{
		if (Color.A <= 0.002f)
		{
			return;
		}
		FSlateDrawElement::MakeBox(C.Out, C.Next(), Rect(C, Center - FVector2f(Radius), FVector2f(Radius * 2.f)), &GlowBrush, ESlateDrawEffect::None, Color);
	}

	FSlateFontInfo Font(FName Typeface, float Size, int32 LetterSpacing)
	{
		FSlateFontInfo F = FCoreStyle::GetDefaultFontStyle(Typeface, FMath::Max(1.f, Size));
		F.LetterSpacing = LetterSpacing;
		return F;
	}

	FVector2f Measure(const FString& Text, const FSlateFontInfo& Font)
	{
		const TSharedRef<FSlateFontMeasure> Measurer = FSlateApplication::Get().GetRenderer()->GetFontMeasureService();
		return FVector2f(Measurer->Measure(Text, Font));
	}

	void Text(FCtx& C, const FString& Str, const FSlateFontInfo& Font, FVector2f Pos, const FLinearColor& Color, bool bShadow)
	{
		if (Color.A <= 0.002f || Str.IsEmpty())
		{
			return;
		}
		const FVector2f Size = Measure(Str, Font);
		if (bShadow)
		{
			const float Off = FMath::Max(1.f, Font.Size * 0.06f);
			FSlateDrawElement::MakeText(C.Out, C.Next(), Rect(C, Pos + FVector2f(Off, Off), Size), Str, Font, ESlateDrawEffect::None,
				FLinearColor(0.f, 0.f, 0.f, Color.A * 0.7f));
		}
		FSlateDrawElement::MakeText(C.Out, C.Next(), Rect(C, Pos, Size), Str, Font, ESlateDrawEffect::None, Color);
	}

	FVector2f TextCentered(FCtx& C, const FString& Str, const FSlateFontInfo& Font, float CenterX, float Y, const FLinearColor& Color, bool bShadow)
	{
		const FVector2f Size = Measure(Str, Font);
		Text(C, Str, Font, FVector2f(CenterX - Size.X * 0.5f, Y), Color, bShadow);
		return Size;
	}

	void Polyline(FCtx& C, const TArray<FVector2f>& Points, const FLinearColor& Color, float Thickness)
	{
		if (Points.Num() < 2 || Color.A <= 0.002f)
		{
			return;
		}
		FSlateDrawElement::MakeLines(C.Out, C.Next(), C.Geo.ToPaintGeometry(), Points, ESlateDrawEffect::None, Color, true, Thickness);
	}
}

// ---------------------------------------------------------------------------------------------
static void Displace(FRandomStream& R, FVector2f A, FVector2f B, float Jag, int32 Detail, TArray<FVector2f>& Out)
{
	TArray<FVector2f> Pts = { A, B };
	float Disp = Jag * (B - A).Size();
	for (int32 D = 0; D < Detail; ++D)
	{
		TArray<FVector2f> NewPts;
		NewPts.Reserve(Pts.Num() * 2);
		NewPts.Add(Pts[0]);
		for (int32 i = 0; i + 1 < Pts.Num(); ++i)
		{
			const FVector2f P0 = Pts[i];
			const FVector2f P1 = Pts[i + 1];
			const FVector2f Dir = P1 - P0;
			const FVector2f Perp = FVector2f(-Dir.Y, Dir.X).GetSafeNormal();
			NewPts.Add((P0 + P1) * 0.5f + Perp * R.FRandRange(-1.f, 1.f) * Disp);
			NewPts.Add(P1);
		}
		Pts = MoveTemp(NewPts);
		Disp *= 0.5f;
	}
	Out = MoveTemp(Pts);
}

void FLightningBolt::Generate(FRandomStream& R, FVector2f Start, FVector2f End, float Jag, int32 Detail, int32 Branches, float Width)
{
	Strokes.Reset();
	FStroke& Main = Strokes.AddDefaulted_GetRef();
	Main.Width = Width;
	Displace(R, Start, End, Jag, Detail, Main.Points);

	const float Len = (End - Start).Size();
	const float BaseAngle = FMath::Atan2(End.Y - Start.Y, End.X - Start.X);
	const int32 N = Main.Points.Num();
	for (int32 b = 0; b < Branches; ++b)
	{
		const int32 Idx = R.RandRange(N / 10, (N * 3) / 4);
		const float Ang = BaseAngle + (R.FRand() < 0.5f ? -1.f : 1.f) * R.FRandRange(0.3f, 0.95f);
		const float BLen = Len * R.FRandRange(0.12f, 0.32f);
		const FVector2f P0 = Strokes[0].Points[Idx];
		const FVector2f P1 = P0 + FVector2f(FMath::Cos(Ang), FMath::Sin(Ang)) * BLen;
		FStroke Branch;
		Branch.Width = Width * R.FRandRange(0.35f, 0.55f);
		Branch.StartIndex = Idx;
		Displace(R, P0, P1, Jag * 1.25f, FMath::Max(3, Detail - 2), Branch.Points);
		Strokes.Add(MoveTemp(Branch));
	}
}

void FLightningBolt::Paint(BlyskuchPaint::FCtx& C, const FSlateBrush& GlowBrush, float Grow, float Alpha, const FLinearColor& GlowColor, float Scale) const
{
	if (!IsValid() || Alpha <= 0.002f || Grow <= 0.f)
	{
		return;
	}
	const TArray<FVector2f>& Main = Strokes[0].Points;
	const int32 MainVisible = FMath::Clamp(FMath::CeilToInt(Grow * Main.Num()), 2, Main.Num());

	// Soft bloom sprites along the visible main channel.
	const int32 Step = FMath::Max(1, Main.Num() / 12);
	for (int32 i = 0; i < MainVisible; i += Step)
	{
		BlyskuchPaint::Glow(C, GlowBrush, Main[i], 150.f * Scale, GlowColor.CopyWithNewOpacity(0.10f * Alpha));
	}
	BlyskuchPaint::Glow(C, GlowBrush, Main[MainVisible - 1], 90.f * Scale, FLinearColor(1, 1, 1, 0.35f * Alpha));

	struct FPass { float Thickness; float Opacity; float WhiteMix; };
	static const FPass Passes[] = { { 20.f, 0.05f, 0.f }, { 9.f, 0.12f, 0.2f }, { 4.f, 0.45f, 0.6f }, { 1.6f, 1.f, 1.f } };

	TArray<FVector2f> Visible;
	for (const FPass& Pass : Passes)
	{
		for (const FStroke& S : Strokes)
		{
			int32 Count = S.Points.Num();
			if (&S != &Strokes[0])
			{
				if (MainVisible <= S.StartIndex)
				{
					continue;
				}
				const float Frac = float(MainVisible - S.StartIndex) / FMath::Max(1.f, Main.Num() * 0.25f);
				Count = FMath::Clamp(FMath::CeilToInt(Frac * S.Points.Num()), 2, S.Points.Num());
			}
			else
			{
				Count = MainVisible;
			}
			Visible.Reset();
			Visible.Append(S.Points.GetData(), Count);
			const FLinearColor Col = FMath::Lerp(GlowColor, FLinearColor::White, Pass.WhiteMix);
			BlyskuchPaint::Polyline(C, Visible, Col.CopyWithNewOpacity(Pass.Opacity * Alpha), FMath::Max(1.f, Pass.Thickness * S.Width * Scale));
		}
	}
}

// ---------------------------------------------------------------------------------------------
void FRainField::Tick(float Dt, FVector2f Size, FRandomStream& R, int32 Count)
{
	if (!Size.Equals(Area, 1.f) || Drops.Num() != Count)
	{
		Area = Size;
		Drops.SetNum(Count);
		for (FDrop& D : Drops)
		{
			D.Pos = FVector2f(R.FRandRange(-0.2f * Size.X, Size.X), R.FRandRange(0.f, Size.Y));
			D.Length = R.FRandRange(18.f, 60.f) * Size.Y / 1080.f;
			D.Speed = R.FRandRange(1500.f, 2600.f) * Size.Y / 1080.f;
			D.Alpha = R.FRandRange(0.25f, 1.f);
		}
	}
	for (FDrop& D : Drops)
	{
		D.Pos += FVector2f(Slant, 1.f) * D.Speed * Dt;
		if (D.Pos.Y > Area.Y + D.Length)
		{
			D.Pos = FVector2f(R.FRandRange(-0.2f * Area.X, Area.X), -D.Length - R.FRandRange(0.f, 80.f));
		}
	}
}

void FRainField::Paint(BlyskuchPaint::FCtx& C, FVector2f Origin, float Alpha) const
{
	if (Alpha <= 0.002f)
	{
		return;
	}
	TArray<FVector2f> Seg;
	Seg.SetNum(2);
	for (const FDrop& D : Drops)
	{
		Seg[0] = Origin + D.Pos;
		Seg[1] = Origin + D.Pos + FVector2f(Slant, 1.f) * D.Length;
		BlyskuchPaint::Polyline(C, Seg, FLinearColor(0.75f, 0.8f, 0.95f, 0.22f * D.Alpha * Alpha), 1.f);
	}
}
