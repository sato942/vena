// SPDX-License-Identifier: AGPL-3.0-only
#pragma once
#define VENA_CONNECTED 1
#ifdef VENA_DESKTOP
#define VENA_TITLE L"Vena   ·   SimpleX Desktop"
#define VENA_CLASS L"VenaDesktopView"
#elif defined(VENA_SHARED)
#define VENA_TITLE L"Vena   ·   Shared test"
#define VENA_CLASS L"VenaSharedTest"
#else
#define VENA_TITLE L"Vena   ·   SimpleX"
#define VENA_CLASS L"VenaMessaging"
#endif
#define VENA_LIMIT 4095
static int finishCore(){return 0;}
