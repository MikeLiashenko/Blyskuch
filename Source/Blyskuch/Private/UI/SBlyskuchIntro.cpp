#include "UI/SBlyskuchIntro.h"

#include "Menu/BlyskuchMenuController.h"
#include "Rendering/DrawElements.h"

#define LOCTEXT_NAMESPACE "BlyskuchIntro"

using namespace BlyskuchPaint;

void SBlyskuchIntro::Construct(const FArguments& InArgs)
{
	A = InArgs._Assets;
	Owner = InArgs._Owner;
	OnFinished = InArgs._OnFinished;
	Rng.Initialize(FMath::Rand());
	BuildTimeline();
}

void SBlyskuchIntro::BuildTimeline()
{

	// Background flashes (out of focus), each followed by its thunder after a "distance" delay.
	Flashes = {
		{ 0.7f,  0, 0.22f, 0.85f, 1.00f, false },
		{ 2.25f, 1, 0.78f, 0.60f, 0.85f, true },
		{ 3.45f, 2, 0.45f, 0.45f, 0.75f, false },
		{ 6.9f,  1, 0.86f, 0.30f, 0.80f, false },
		{ 11.7f, 0, 0.12f, 0.40f, 0.90f, true },
		{ 12.9f, 2, 0.84f, 0.30f, 0.80f, false },
	};

	// All the sound is one soundtrack locked to the film (S_IntroScore, started in Tick); the menu's rain and
	// music take over at the end.
	Events.Reset();
	Events.Add({ TEnd - 2.0f, true, [this]() { if (Owner.IsValid()) { Owner->SetRainVolume(0.3f, 3.0f); Owner->SetMusicVolume(0.8f, 3.0f); } } });
	Events.Add({ TEnd, true, [this]()
	{
		if (!bFinished)
		{
			bFinished = true;
			if (Owner.IsValid()) Owner->StopIntroScore(2.5f);
			OnFinished.ExecuteIfBound();
		}
	} });
}

void SBlyskuchIntro::FireEvents()
{
	for (FEvent& E : Events)
	{
		if (!E.bFired && Time >= E.Time)
		{
			E.bFired = true;
			E.Action();
		}
	}
}

void SBlyskuchIntro::JumpTo(float NewTime)
{
	if (NewTime <= Time)
	{
		return;
	}
	for (FEvent& E : Events)
	{
		if (!E.bFired && E.Time < NewTime)
		{
			E.bFired = true;
			if (E.bAlwaysRun)
			{
				E.Action();
			}
		}
	}
	Time = NewTime;
	if (Owner.IsValid())
	{
		if (bVideo) Owner->SeekIntroMovie(NewTime);
		Owner->PlayIntroScore(NewTime);
	}
}

void SBlyskuchIntro::SkipAhead()
{
	if (Time < TTitle - 0.3f)
	{
		JumpTo(TTitle - 0.25f);
	}
	else if (Time < TEnd - 0.8f)
	{
		JumpTo(TEnd - 0.8f);
	}
}

FReply SBlyskuchIntro::OnKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent)
{
	SkipAhead();
	return FReply::Handled();
}

FReply SBlyskuchIntro::OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent)
{
	SkipAhead();
	return FReply::Handled();
}

void SBlyskuchIntro::EnsureBolts(FVector2f Size)
{
	if (Size.Equals(BoltsBuiltFor, 1.f))
	{
		return;
	}
	BoltsBuiltFor = Size;
	const float S = Size.Y / 1080.f;
	const FVector2f Center = Size * 0.5f;
	// The strike lands on the collision point at the heart of the XCollider emblem.
	const FVector2f Emblem = Center + FVector2f(0.f, -135.f * S);
	StrikeBolt.Generate(Rng, FVector2f(Center.X + Rng.FRandRange(-260.f, 260.f) * S, -30.f), Emblem, 0.16f, 8, 7, 1.6f * S);
	const FVector2f TitleHit = FVector2f(Center.X + 40.f * S, Size.Y * 0.43f);
	TitleBolt.Generate(Rng, FVector2f(Center.X + Rng.FRandRange(-320.f, 320.f) * S, -30.f), TitleHit, 0.16f, 8, 6, 1.5f * S);
}

float SBlyskuchIntro::Flicker(float T)
{
	if (T < 0.f || T > 1.4f)
	{
		return 0.f;
	}
	const float P = FMath::Max3(Pulse(T, 0.f, 1.f, 0.06f), Pulse(T, 0.11f, 0.7f, 0.05f), Pulse(T, 0.26f, 0.95f, 0.14f));
	return FMath::Clamp(P * Smooth(0.f, 0.015f, T), 0.f, 1.f);
}

float SBlyskuchIntro::SkyLight() const
{
	float L = 0.f;
	for (const FAmbientFlash& F : Flashes)
	{
		L = FMath::Max(L, Flicker(Time - F.Start) * F.Strength * 0.75f);
	}
	for (float Strike : { TStrike, TTitle })
	{
		const float T = Time - Strike;
		if (T >= 0.f)
		{
			L = FMath::Max(L, FMath::Max(Pulse(T, 0.06f, 1.f, 0.35f), Pulse(T, 0.28f, 0.8f, 0.3f)));
		}
	}
	return FMath::Clamp(L, 0.f, 1.f);
}

void SBlyskuchIntro::Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime)
{
	const float Dt = FMath::Min(InDeltaTime, 0.1f);
	if (!bStarted)
	{
		// black until the film's first frames are up (the decoder takes a moment), so picture and sound start together
		WaitTime += Dt;
		const bool bPlaying = A->bIntroMovie && Owner.IsValid() && Owner->IsIntroMoviePlaying();
		if (!bPlaying && A->bIntroMovie && WaitTime < 4.f)
		{
			return;
		}
		bStarted = true;
		bVideo = bPlaying;
		if (Owner.IsValid())
		{
			Owner->PlayIntroScore(0.f);
		}
	}
	Time += Dt;
	if (bVideo && Owner.IsValid() && Owner->IsIntroMoviePlaying())
	{
		// follow the film clock when it runs ahead (a hitch on our side)
		const float VT = Owner->GetIntroMovieTime();
		if (VT > Time + 0.1f)
		{
			Time = VT;
		}
	}
	FireEvents();

	const FVector2f Size = FVector2f(AllottedGeometry.GetLocalSize());
	Rain.Tick(Dt, Size, Rng, 240);
	EnsureBolts(Size);

	// Electric arcs crawling over the collider ring while the logo is charged.
	ArcTimer -= Dt;
	const bool bCharged = (Time > TStrike && Time < TStrike + 2.4f) || (Time > TStrike + 3.2f && Time < TStrike + 3.5f);
	if (ArcTimer <= 0.f)
	{
		ArcTimer = 0.055f;
		Arcs.Reset();
		if (bCharged)
		{
			const float S = Size.Y / 1080.f;
			const FVector2f Emblem = Size * 0.5f + FVector2f(0.f, -135.f * S);
			const float Radius = 150.f * S;
			const int32 Num = Rng.RandRange(1, 3);
			for (int32 i = 0; i < Num; ++i)
			{
				const float A0 = Rng.FRandRange(0.f, 2.f * PI);
				const float A1 = A0 + Rng.FRandRange(0.3f, 0.9f) * (Rng.FRand() < 0.5f ? -1.f : 1.f);
				const FVector2f P0 = Emblem + FVector2f(FMath::Cos(A0), FMath::Sin(A0)) * Radius;
				const FVector2f P1 = Emblem + FVector2f(FMath::Cos(A1), FMath::Sin(A1)) * Radius * Rng.FRandRange(1.02f, 1.3f);
				Arcs.AddDefaulted_GetRef().Generate(Rng, P0, P1, 0.3f, 4, Rng.RandRange(0, 1), 0.55f * S);
			}
		}
	}
}

int32 SBlyskuchIntro::OnPaint(const FPaintArgs& Args, const FGeometry& Geo, const FSlateRect& MyCullingRect,
	FSlateWindowElementList& Out, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	FCtx C{ Geo, Out, LayerId };
	const FVector2f Size = FVector2f(Geo.GetLocalSize());
	const float S = Size.Y / 1080.f;
	const FVector2f Center = Size * 0.5f;

	Box(C, FVector2f::ZeroVector, Size, FLinearColor::Black);
	if (!bStarted)
	{
		return C.Layer;
	}
	const float Light = SkyLight();
	if (bVideo)
	{
		// --- the film ---
		Cover(C, A->IntroMovie, FVector2f::ZeroVector, Size, 1.f, FVector2f(0.5f, 0.5f), FLinearColor::White);
	}
	else
	{
	// --- Sky: pitch black clouds, lit from inside by the flashes ---
	const float Drift = 1.04f + Time * 0.004f;
	Cover(C, A->SkyDark, FVector2f::ZeroVector, Size, Drift, FVector2f(0.5f, 0.45f), FLinearColor(1, 1, 1, Smooth(0.f, 2.f, Time)));
	Cover(C, A->SkyLit, FVector2f::ZeroVector, Size, Drift, FVector2f(0.5f, 0.45f), FLinearColor(1, 1, 1, Light));

	// --- Out-of-focus lightning in the distance ---
	for (const FAmbientFlash& F : Flashes)
	{
		const float Fl = Flicker(Time - F.Start) * F.Strength;
		if (Fl <= 0.01f)
		{
			continue;
		}
		const FSlateBrush& Bolt = A->BlurBolts[F.Bolt];
		const float H = Size.Y * F.Scale;
		const float W = H * Bolt.ImageSize.X / Bolt.ImageSize.Y;
		FSlateBrush Flipped = Bolt;
		if (F.bFlip)
		{
			Flipped.SetUVRegion(FBox2f(FVector2f(1.f, 0.f), FVector2f(0.f, 1.f)));
		}
		Glow(C, A->Glow, FVector2f(Size.X * F.X, Size.Y * 0.25f), 520.f * S, FLinearColor(0.55f, 0.6f, 1.f, 0.25f * Fl));
		Box(C, FVector2f(Size.X * F.X - W * 0.5f, -Size.Y * 0.04f), FVector2f(W, H), FLinearColor(1, 1, 1, Fl), &Flipped);
	}

	Rain.Paint(C, FVector2f::ZeroVector, 0.55f + Light * 0.6f);
	}

	const FLinearColor BoltBlue(0.55f, 0.7f, 1.f, 1.f);

	// --- Strike #1 -> XCollider ---
	{
		const float T = Time - TStrike;
		if (T >= 0.f && T < 1.6f && !bVideo)
		{
			const float Grow = Smooth(0.f, 0.075f, T);
			const float BoltA = T < 0.075f ? 1.f : FMath::Max(Pulse(T, 0.075f, 1.f, 0.22f), Pulse(T, 0.3f, 0.85f, 0.2f));
			StrikeBolt.Paint(C, A->Glow, Grow, BoltA, BoltBlue, S);
		}

		const float LogoA = Smooth(TStrike + 0.07f, TStrike + 0.35f, Time) * (1.f - Smooth(TLogoOut, TLogoOut + 0.8f, Time));
		if (LogoA > 0.f)
		{
			if (bVideo)
			{
				Box(C, FVector2f::ZeroVector, Size, FLinearColor(0.f, 0.f, 0.02f, 0.55f * LogoA));
			}
			const float Settle = 1.f + 0.12f * FMath::Exp(-FMath::Max(T, 0.f) * 1.6f);
			const float Push = 1.f + 0.015f * FMath::Max(T, 0.f) + 0.06f * Smooth(TLogoOut, TLogoOut + 0.8f, Time);
			const float Width = 820.f * S * Settle * Push;
			const FVector2f LogoCenter = Center + FVector2f(0.f, -20.f * S);
			const float Pulse01 = 0.85f + 0.15f * FMath::Sin(Time * 3.1f);
			Glow(C, A->Glow, LogoCenter + FVector2f(0.f, -115.f * S), 520.f * S, FLinearColor(0.2f, 0.55f, 1.f, 0.22f * LogoA * Pulse01));
			Image(C, A->XColliderLogo, LogoCenter, Width, FLinearColor(1, 1, 1, LogoA));

			for (const FLightningBolt& Arc : Arcs)
			{
				Arc.Paint(C, A->Glow, 1.f, 0.9f * LogoA, FLinearColor(0.3f, 0.75f, 1.f), S * 0.6f);
			}

			const float PresentsA = LogoA * Smooth(TStrike + 1.6f, TStrike + 2.6f, Time);
			TextCentered(C, LOCTEXT("Presents", "PRESENTS").ToString(), Font("Regular", 15.f * S, 900), Center.X,
				LogoCenter.Y + 330.f * S * Settle, FLinearColor(0.75f, 0.82f, 1.f, 0.85f * PresentsA));
		}
	}

	// --- Strike #2 -> BLYSKUCH title ---
	{
		const float T = Time - TTitle;
		if (T >= 0.f && T < 1.6f && !bVideo)
		{
			const float Grow = Smooth(0.f, 0.07f, T);
			const float BoltA = T < 0.07f ? 1.f : FMath::Max(Pulse(T, 0.07f, 1.f, 0.22f), Pulse(T, 0.32f, 0.8f, 0.2f));
			TitleBolt.Paint(C, A->Glow, Grow, BoltA, FLinearColor(0.75f, 0.7f, 1.f), S);
		}
		const float TitleA = Smooth(TTitle + 0.06f, TTitle + 0.3f, Time) * (1.f - Smooth(TEnd - 0.7f, TEnd - 0.1f, Time));
		if (TitleA > 0.f)
		{
			if (bVideo)
			{
				Box(C, FVector2f::ZeroVector, Size, FLinearColor(0.f, 0.f, 0.02f, 0.3f * TitleA));
			}
			const float Settle = 1.f + 0.1f * FMath::Exp(-FMath::Max(T, 0.f) * 1.8f) + 0.012f * FMath::Max(T, 0.f);
			const FVector2f TitleCenter(Center.X, Size.Y * 0.45f);
			Glow(C, A->Glow, TitleCenter, 640.f * S, FLinearColor(1.f, 0.75f, 0.3f, 0.08f * TitleA));
			Image(C, A->GameLogo, TitleCenter, 1250.f * S * Settle, FLinearColor(1, 1, 1, TitleA));

			const float TagA = TitleA * Smooth(TTitle + 0.9f, TTitle + 1.8f, Time);
			TextCentered(C, LOCTEXT("Tagline", "STORM CHASERS").ToString(), Font("BoldCondensed", 26.f * S, 650), Center.X,
				TitleCenter.Y + 165.f * S * Settle, FLinearColor(0.55f, 0.8f, 1.f, TagA), true);

			// Loading spinner, bottom right.
			const float LoadA = TitleA * Smooth(TTitle + 1.2f, TTitle + 1.8f, Time);
			if (LoadA > 0.f)
			{
				const FVector2f SpinC(Size.X - 70.f * S, Size.Y - 62.f * S);
				TArray<FVector2f> ArcPts;
				const float Start = Time * 6.f;
				for (int32 i = 0; i <= 24; ++i)
				{
					const float Ang = Start + i * (1.5f * PI / 24.f);
					ArcPts.Add(SpinC + FVector2f(FMath::Cos(Ang), FMath::Sin(Ang)) * 16.f * S);
				}
				Polyline(C, ArcPts, FLinearColor(1, 1, 1, 0.9f * LoadA), 3.f * S);
				const FSlateFontInfo LF = Font("Regular", 15.f * S, 150);
				const FString Label = LOCTEXT("Loading", "LOADING").ToString();
				const FVector2f LS = Measure(Label, LF);
				Text(C, Label, LF, FVector2f(SpinC.X - 34.f * S - LS.X, SpinC.Y - LS.Y * 0.5f), FLinearColor(1, 1, 1, 0.9f * LoadA));
			}
		}
	}

	// --- Full-screen flash of the strikes ---
	float Flash = 0.f;
	for (float Strike : { TStrike, TTitle })
	{
		const float T = Time - Strike;
		if (T >= 0.f)
		{
			Flash = FMath::Max(Flash, FMath::Max(Pulse(T, 0.07f, 0.95f, 0.1f), Pulse(T, 0.3f, 0.45f, 0.09f)));
		}
	}
	Box(C, FVector2f::ZeroVector, Size, FLinearColor(0.85f, 0.9f, 1.f, FMath::Clamp(Flash * (bVideo ? 0.75f : 1.f), 0.f, 1.f)));

	// Skip hint during the first part.
	const float HintA = Smooth(1.5f, 2.5f, Time) * (1.f - Smooth(TTitle - 1.f, TTitle - 0.5f, Time)) * 0.4f;
	if (HintA > 0.f)
	{
		const FSlateFontInfo HF = Font("Regular", 13.f * S, 100);
		const FString Hint = LOCTEXT("Skip", "Press any key to skip").ToString();
		const FVector2f HS = Measure(Hint, HF);
		Text(C, Hint, HF, FVector2f(Size.X - HS.X - 48.f * S, Size.Y - HS.Y - 40.f * S), FLinearColor(1, 1, 1, HintA));
	}

	// Fade to black before the hand-off.
	Box(C, FVector2f::ZeroVector, Size, FLinearColor(0, 0, 0, Smooth(TEnd - 0.6f, TEnd, Time)));
	return C.Layer;
}

#undef LOCTEXT_NAMESPACE
