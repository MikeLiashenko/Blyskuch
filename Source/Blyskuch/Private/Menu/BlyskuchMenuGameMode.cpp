#include "Menu/BlyskuchMenuGameMode.h"

#include "Menu/BlyskuchMenuController.h"

ABlyskuchMenuGameMode::ABlyskuchMenuGameMode()
{
	PlayerControllerClass = ABlyskuchMenuController::StaticClass();
	DefaultPawnClass = nullptr;
}
