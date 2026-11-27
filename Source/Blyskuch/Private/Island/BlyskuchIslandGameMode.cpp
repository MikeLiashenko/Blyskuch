#include "Island/BlyskuchIslandGameMode.h"

#include "Island/BlyskuchFlyPawn.h"
#include "Island/BlyskuchIslandController.h"

ABlyskuchIslandGameMode::ABlyskuchIslandGameMode()
{
	DefaultPawnClass = ABlyskuchFlyPawn::StaticClass();
	PlayerControllerClass = ABlyskuchIslandController::StaticClass();
	HUDClass = nullptr;
}
