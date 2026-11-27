#pragma once

#include "CoreMinimal.h"
#include "GameFramework/PlayerController.h"
#include "BlyskuchIslandController.generated.h"

class SBlyskuchIslandHUD;
class UTexture2D;
class USoundBase;
class ABlyskuchFlyPawn;
class ABlyskuchJack;
class ABlyskuchCar;
class ABlyskuchCrowd;
class ADirectionalLight;

enum class EBlyskuchPlayMode : uint8 { OnFoot, Driving, Fly };

/** The navigator's current route along the road graph. */
struct FBlyskuchRoute
{
	bool bActive = false;
	FString Name;
	FVector Dest = FVector::ZeroVector;
	TArray<FVector> Points;     // cm
	TArray<int32> Nodes;
	int32 Progress = 0;         // index of the next point
	float Remaining = 0.f;      // cm
	// next manoeuvre
	int32 TurnDir = 0;          // -1 left, 1 right, 0 straight on, 2 destination
	float TurnDist = 0.f;       // cm
	float TurnAngle = 0.f;      // deg, signed
	float OffRoute = 0.f;       // s spent away from the route
	float Arrived = -100.f;     // game time of the last arrival
};

/** A named spot on the island (generated from Tools/island/layout.py). */
struct FBlyskuchPlace
{
	FString Name;
	FVector Location; // ground point, cm
};

/**
 * Island viewer: owns the HUD (location, minimap, island map, pause menu), teleports between
 * named places and lets the player move the sun.
 *
 * Command line: -BlyskuchShots captures verification screenshots to Saved/AutoShots and quits.
 */
/** -BlyskuchCine=<file>: one clip of the intro film, captured frame by frame (see BlyskuchIslandCine.cpp) */
struct FBlyskuchCineBolt
{
	float T = 0.f;
	float Ahead = 0.f;
	float Side = 0.f;
	bool bFired = false;
};
struct FBlyskuchCineClip
{
	FString Name;
	FString Type;
	float Seconds = 5.f;
	TArray<float> P;
	float Fov = 50.f;
	float TimeScale = 1.f;
	int32 Warmup = 150;
	TArray<FBlyskuchCineBolt> Bolts;
};

UCLASS()
class BLYSKUCH_API ABlyskuchIslandController : public APlayerController
{
	GENERATED_BODY()

public:
	ABlyskuchIslandController();

	const TArray<FBlyskuchPlace>& GetPlaces() const { return Places; }
	int32 GetNearestPlace(const FVector& Location, float& OutDistance) const;

	/** fly mode: aerial view of the place; playing: fast travel there */
	void TeleportToPlace(int32 Index);
	void FastTravel(const FVector& Target, const FString& Name);
	void SetRouteToPlace(int32 Index);
	void SetRouteTo(const FVector& Dest, const FString& Name);
	void ClearRoute();
	const FBlyskuchRoute& GetRoute() const { return Route; }

	EBlyskuchPlayMode GetPlayMode() const { return Mode; }
	float GetGameTime() const { return GameTime; }
	/** 1 while the island is still streaming in after the level load (the loading screen covers it), then fades */
	float GetLoadingAlpha() const;
	ABlyskuchCar* GetCar() const { return Car.Get(); }
	ABlyskuchJack* GetJack() const { return Jack.Get(); }
	/** Jack is next to the car and can get in */
	bool CanEnterCar() const;
	FVector GetPlayerLocation() const;
	/** camera yaw (deg) */
	float GetViewYaw() const;
	/** heading of the player (deg) */
	float GetPlayerYaw() const;
	float GetPlayerSpeed() const;
	void OpenMap();
	void CloseOverlays();
	void OpenPause();
	void ReturnToMainMenu();
	void QuitGame();
	void PlayUISound(int32 Which, float Volume = 1.f);

	ABlyskuchFlyPawn* GetFlyPawn() const;
	class ABlyskuchWeather* GetWeather() const { return Weather.Get(); }
	/** radar / satellite / surface analysis screen (Product = EBlyskuchProduct) */
	void OpenWeather(int32 Product, int32 Scale = -1);
	float GetSunPitch() const;

protected:
	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;
	virtual void PlayerTick(float DeltaTime) override;

private:
	void ApplyGameInput();
	void SetPawnInput(bool bEnabled);
	void SpawnPlayer(const FVector& Near);
	void EnterCar();
	void ExitCar();
	void ToggleFly();
	void UpdateRoute(float Dt);
	/** a road node near Location and the road direction there: car spot on the right lane, sidewalk spot beside it */
	bool FindRoadSpot(const FVector& Location, FVector& OutCar, float& OutYaw, FVector& OutWalk) const;
	/** the current route moved onto the right-hand lane (the graph runs down the road's middle: on a divided
	 *  highway that is the median), for the car's autopilot */
	TArray<FVector> RouteLanePoints() const;
	void PlayShot(const FVector& Loc, int32 PlayMode, float CamYaw, float CamPitch, int32 RoutePlace);
	void ApplyUIInput();
	void ScheduleAutoShots();
	void ShotView(const FVector& Location, const FRotator& Rotation);
	void SpawnBuildingTest();
	void StartMapRender();
	void MapTileStep(int32 Tile);
	int32 UncullAll();
	UPROPERTY(Transient)
	TObjectPtr<class UTextureRenderTarget2D> MapRT;
	TWeakObjectPtr<class ASceneCapture2D> MapCap;
	TArray<FColor> MapPixels;
	int32 MapTiles = 8;
	int32 MapPx = 1024;
	double MapTileCm = 800000.0;
	double MapAltCm = 15000000.0;
	int32 MapOnly = -1;
	FVector TestOrigin = FVector::ZeroVector;
	TArray<FString> ShotNames;
	TWeakObjectPtr<class ABlyskuchCity> City;
	TWeakObjectPtr<class ABlyskuchForest> Forest;
	TWeakObjectPtr<class ABlyskuchWeather> Weather;
	TArray<TWeakObjectPtr<class ABlyskuchInterior>> TestInteriors;
	void RotateSun(float DeltaPitch, float DeltaYaw);

	TArray<FBlyskuchPlace> Places;
	TSharedPtr<SBlyskuchIslandHUD> HUD;

	UPROPERTY(Transient)
	TObjectPtr<UTexture2D> MapTexture;

	UPROPERTY(Transient)
	TArray<TObjectPtr<UTexture2D>> LoadingTextures;

	UPROPERTY(Transient)
	TArray<TObjectPtr<USoundBase>> UISounds;

	TWeakObjectPtr<ADirectionalLight> Sun;
	TWeakObjectPtr<ABlyskuchFlyPawn> FlyPawn;
	TWeakObjectPtr<ABlyskuchJack> Jack;
	TWeakObjectPtr<ABlyskuchCar> Car;
	TWeakObjectPtr<ABlyskuchCrowd> Crowd;
	EBlyskuchPlayMode Mode = EBlyskuchPlayMode::Fly;
	EBlyskuchPlayMode ModeBeforeFly = EBlyskuchPlayMode::OnFoot;
	FBlyskuchRoute Route;
	float GameTime = 0.f;
	int32 LastTeleport = -1;
	int32 PlayFrames = 0;
	float LoadingDoneAt = -1.f;
	bool bShowLoading = false;

	// intro film capture
	void StartCine(const FString& File);
	void CineTick(float Dt);
	void CineBeginClip();
	bool CineCamera(float T, float Dt, FVector& OutLoc, FRotator& OutRot);
	TArray<FBlyskuchCineClip> CineClips;
	int32 CineClip = -1;
	int32 CineFrame = 0;
	FVector CineStorm = FVector::ZeroVector;
	FVector2D CineMotion = FVector2D::ZeroVector;
	float CineYaw = 0.f;
	float CineGround0 = 0.f;
	float CineGround1 = 0.f;
	FString CineDir;
	TWeakObjectPtr<class ACameraActor> CineCam;
};
