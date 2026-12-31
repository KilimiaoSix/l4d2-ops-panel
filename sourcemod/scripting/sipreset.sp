#include <sourcemod>
#pragma newdecls required
#pragma semicolon 1

// Infected Bots reloads its data when the selector changes. Alternate two private
// profiles so consecutive custom saves never need to reload the plugin or map.
public Plugin myinfo = { name = "SI Preset", author = "local", description = "!preset auto|te8|te12|te16|custom <count> <min> <max>", version = "2.0", url = "" };

char g_sPreset[32] = "auto";
char g_sPath[PLATFORM_MAX_PATH];
int g_Count, g_Low, g_High;

bool Quick(const char[] p)
{
	return StrEqual(p, "auto") || StrEqual(p, "te8") || StrEqual(p, "te12") || StrEqual(p, "te16");
}

bool Custom(const char[] p)
{
	return StrEqual(p, "panel_si_a") || StrEqual(p, "panel_si_b");
}

int Capacity()
{
	// The largest stock template allows 3 of each of 6 types. Keep a Tank slot free.
	int players = 4;
	ConVar survivors = FindConVar("survivor_limit");
	ConVar slots = FindConVar("sv_maxplayers");
	if (survivors != null && survivors.IntValue > players) players = survivors.IntValue;
	if (slots != null && slots.IntValue > players) players = slots.IntValue;
	int available = MaxClients - players - 1;
	if (available < 0) return 0;
	return available < 18 ? available : 18;
}

void ProfilePath(const char[] profile, char[] path, int size)
{
	BuildPath(Path_SM, path, size, "data/l4dinfectedbots/%s.cfg", profile);
}

bool ReadCustom(const char[] profile, int &count, int &low, int &high)
{
	char path[PLATFORM_MAX_PATH];
	ProfilePath(profile, path, sizeof(path));
	KeyValues kv = new KeyValues("l4dinfectedbots");
	bool valid = kv.ImportFromFile(path) && kv.GetNum("panel_si_version") == 1
		&& kv.JumpToKey("Maps") && kv.GoBack() && kv.JumpToKey("Settings") && kv.JumpToKey("default");
	if (valid)
	{
		count = kv.GetNum("max_specials", -1);
		low = kv.GetNum("spawn_time_min");
		high = kv.GetNum("spawn_time_max");
		valid = count >= 0 && count <= 18 && low >= 1 && low <= high && high <= 180;
	}
	delete kv;
	return valid;
}

public void OnPluginStart()
{
	BuildPath(Path_SM, g_sPath, sizeof(g_sPath), "data/sipreset.txt");
	RegAdminCmd("sm_preset", Cmd_Preset, ADMFLAG_ROOT, "sm_preset [auto|te8|te12|te16|custom <count> <min> <max>]");
	RegConsoleCmd("sm_presetinfo", Cmd_Info, "Show current SI preset");
	File f = OpenFile(g_sPath, "r");
	if (f != null) { f.ReadLine(g_sPreset, sizeof(g_sPreset)); TrimString(g_sPreset); delete f; }
	if (!Quick(g_sPreset) && !(Custom(g_sPreset) && ReadCustom(g_sPreset, g_Count, g_Low, g_High)))
		strcopy(g_sPreset, sizeof(g_sPreset), "auto");
}

// Timers can stall while hibernating. Restore at map start, and again if a later CFG reset the selector.
public void OnMapStart() { Apply(false); }
public void OnConfigsExecuted()
{
	if (Custom(g_sPreset) && !Selected()) Apply(false);
}

bool Selected()
{
	ConVar selector = FindConVar("l4d_infectedbots_read_data");
	if (selector == null) return false;
	char current[64];
	selector.GetString(current, sizeof(current));
	return StrEqual(current, StrEqual(g_sPreset, "auto") ? "" : g_sPreset);
}

bool Apply(bool announce)
{
	// The helper ships in the minimal pack but must not alter vanilla gameplay.
	ConVar selector = FindConVar("l4d_infectedbots_read_data");
	if (selector == null) return false;
	int commons = 30, mobmin = 10, mobmax = 30, mega = 50;
	if (StrEqual(g_sPreset, "te16") || (Custom(g_sPreset) && g_Count > 12)) { commons = 20; mobmax = 15; mega = 35; }
	else if (StrEqual(g_sPreset, "te12") || StrEqual(g_sPreset, "auto") || (Custom(g_sPreset) && g_Count > 8)) { commons = 25; mobmax = 20; mega = 40; }
	selector.SetString(StrEqual(g_sPreset, "auto") ? "" : g_sPreset);
	if (!Selected()) return false;
	ServerCommand("sm_cvar z_common_limit %d", commons);
	ServerCommand("sm_cvar z_mob_spawn_min_size %d", mobmin);
	ServerCommand("sm_cvar z_mob_spawn_max_size %d", mobmax);
	ServerCommand("sm_cvar z_mega_mob_size %d", mega);
	if (announce)
	{
		if (Custom(g_sPreset)) PrintToChatAll("[预设] 特感上限 %d，刷新间隔 %d–%d 秒", g_Count, g_Low, g_High);
		else PrintToChatAll("[预设] 特感强度: %s (普通僵尸上限 %d)", g_sPreset, commons);
	}
	LogMessage("sipreset applied: %s (commons %d)", g_sPreset, commons);
	return true;
}

// Patch the default and all survivor-count blocks, including map-specific overrides.
bool PatchSections(KeyValues kv, int count, int low, int high)
{
	if (!kv.GotoFirstSubKey()) return true;
	do
	{
		if (kv.GetNum("tank_limit", 0) > 1) return false;
		kv.SetNum("max_specials", count);
		kv.SetNum("spawn_time_min", low);
		kv.SetNum("spawn_time_max", high);
		kv.SetNum("coop_versus_spawn_time_min", low);
		kv.SetNum("coop_versus_spawn_time_max", high);
	}
	while (kv.GotoNextKey());
	return kv.GoBack();
}

bool BuildProfile(KeyValues kv, int count, int low, int high)
{
	char path[PLATFORM_MAX_PATH];
	ProfilePath(count <= 8 ? "te8" : (count <= 12 ? "te12" : "te16"), path, sizeof(path));
	if (!kv.ImportFromFile(path)) return false;
	kv.SetNum("panel_si_version", 1);
	if (!kv.JumpToKey("Settings") || !kv.JumpToKey("default") || !kv.GoBack()) return false;
	if (!PatchSections(kv, count, low, high) || !kv.GoBack() || !kv.JumpToKey("Maps")) return false;
	if (kv.GotoFirstSubKey())
	{
		do
		{
			if (!PatchSections(kv, count, low, high)) return false;
		}
		while (kv.GotoNextKey());
	}
	else
	{
		// KeyValues drops empty sections on export. Infected Bots requires Maps
		// even without any map overrides and only looks up the current map here.
		kv.SetNum("panel_si_version", 1);
	}
	kv.Rewind();
	return true;
}

bool SaveCustom(const char[] profile, int count, int low, int high)
{
	char target[PLATFORM_MAX_PATH], temp[PLATFORM_MAX_PATH];
	ProfilePath(profile, target, sizeof(target));
	int n, a, b;
	if (FileExists(target) && !ReadCustom(profile, n, a, b)) return false;
	ProfilePath("panel_si_next", temp, sizeof(temp));
	if (FileExists(temp)) return false;
	KeyValues kv = new KeyValues("l4dinfectedbots");
	bool ok = BuildProfile(kv, count, low, high) && kv.ExportToFile(temp);
	delete kv;
	ok = ok && ReadCustom("panel_si_next", n, a, b) && n == count && a == low && b == high && RenameFile(target, temp);
	if (!ok && FileExists(temp)) DeleteFile(temp);
	return ok;
}

bool SaveSelection(const char[] p)
{
	char temp[PLATFORM_MAX_PATH];
	Format(temp, sizeof(temp), "%s.tmp", g_sPath);
	File f = OpenFile(temp, "w");
	if (f == null) return false;
	bool ok = f.WriteLine("%s", p);
	delete f;
	if (ok && RenameFile(g_sPath, temp)) return true;
	DeleteFile(temp);
	return false;
}

bool NumberArg(int index, int &value)
{
	char text[16];
	GetCmdArg(index, text, sizeof(text));
	int len = strlen(text);
	return len > 0 && len <= 3 && StringToIntEx(text, value) == len;
}

public Action Cmd_Preset(int client, int args)
{
	if (FindConVar("l4d_infectedbots_read_data") == null) {
		ReplyToCommand(client, "[Preset] Infected Bots is not loaded; install the infected pack first.");
		return Plugin_Handled;
	}
	if (args < 1)
	{
		if (Custom(g_sPreset) && Selected())
			ReplyToCommand(client, "[预设] 当前: custom | SI_CAP=%d SI_CUSTOM=%d,%d,%d", Capacity(), g_Count, g_Low, g_High);
		else if (Custom(g_sPreset))
			ReplyToCommand(client, "[预设] 当前: unknown | SI_CAP=%d", Capacity());
		else
			ReplyToCommand(client, "[预设] 当前: %s | 可选: auto te8 te12 te16 custom | SI_CAP=%d", g_sPreset, Capacity());
		return Plugin_Handled;
	}
	char p[32]; GetCmdArg(1, p, sizeof(p)); TrimString(p);
	int count, low, high;
	if (StrEqual(p, "custom"))
	{
		if (args != 4 || !NumberArg(2, count) || !NumberArg(3, low) || !NumberArg(4, high)
			|| count < 0 || low < 1 || low > high || high > 180)
		{
			ReplyToCommand(client, "SI_ERROR=arguments");
			return Plugin_Handled;
		}
		if (count > Capacity()) { ReplyToCommand(client, "SI_ERROR=capacity"); return Plugin_Handled; }
		strcopy(p, sizeof(p), StrEqual(g_sPreset, "panel_si_a") ? "panel_si_b" : "panel_si_a");
		if (!SaveCustom(p, count, low, high)) { ReplyToCommand(client, "SI_ERROR=profile"); return Plugin_Handled; }
	}
	else if (args != 1 || !Quick(p))
	{
		ReplyToCommand(client, "[预设] 无效，可选: auto te8 te12 te16 custom <数量> <最短秒数> <最长秒数>");
		return Plugin_Handled;
	}
	if (!SaveSelection(p)) { ReplyToCommand(client, "SI_ERROR=save"); return Plugin_Handled; }
	strcopy(g_sPreset, sizeof(g_sPreset), p);
	g_Count = count; g_Low = low; g_High = high;
	if (!Apply(true)) ReplyToCommand(client, "SI_ERROR=apply");
	else if (Custom(p)) ReplyToCommand(client, "SI_SAVED");
	return Plugin_Handled;
}

public Action Cmd_Info(int client, int args)
{
	if (Custom(g_sPreset)) ReplyToCommand(client, "[预设] 特感上限 %d，刷新间隔 %d–%d 秒", g_Count, g_Low, g_High);
	else ReplyToCommand(client, "[预设] 当前特感强度: %s", g_sPreset);
	return Plugin_Handled;
}
