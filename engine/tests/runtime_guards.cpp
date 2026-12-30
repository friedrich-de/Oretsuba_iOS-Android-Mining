// Faults that upstream (galhack/Oretsuba_iOS) found and this fork took over,
// each in its smallest form:
//  - a second engine in the same process has its own strings for N_b, and a
//    character's name shows as soon as it is no longer hidden;
//  - a string or a copy that goes to an address outside the scripts' memory
//    raises the machine's fault and writes nowhere;
//  - a quick save or auto save that cannot be written leaves the ring where
//    it was, so quick load still finds the newest save;
//  - the sound effect SE23 is se023.ogg in the game's archive, and no other
//    missing file is taken for one that is there.
// Needs no game files.
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <set>
#include <string>
#include <unistd.h>
#include <vector>

#include "core/engine.h"
#ifdef __APPLE__
#include "platform/apple/apple_platform.h"
using HostPlatform = ore::ApplePlatform;
#else
#include "linux/linux_platform.h"
using HostPlatform = ore::LinuxPlatform;
#endif

namespace ore { void register_system_natives(Engine &); }

namespace {

int g_checks = 0;
bool g_ok = true;

void check(bool value, const char *message) {
	++g_checks;
	if (value) return;
	fprintf(stderr, "FAIL: %s\n", message);
	g_ok = false;
}

int32_t call(ore::Engine &e, int native, std::vector<uint32_t> words) {
	ore::VmMemory &mem = e.vm.mem();
	uint32_t args = mem.alloc(words.size() * 4, "arguments");
	for (size_t i = 0; i < words.size(); ++i) mem.wr32(args + uint32_t(i) * 4, words[i]);
	int32_t r = e.vm.native(native)(e.vm, args);
	mem.free(args);
	return r;
}

void voice_strings(const std::string &saves) {
	const uint32_t kName = 3, kDisplayName = 5;
	for (int start = 1; start <= 2; ++start) {
		HostPlatform platform(saves);
		ore::Engine engine(platform, {});
		ore::register_system_natives(engine);
		ore::VmMemory &mem = engine.vm.mem();
		ore::VoiceCharacter asuka, kyou;
		asuka.name = "ASUKA";
		kyou.name = "KYOU";
		kyou.flag = true;  // hidden until heard
		engine.sound.voice_info().characters = {asuka, kyou};

		// In the second start other things lie where the first one had its strings.
		std::vector<uint32_t> own;
		while (start == 2 && own.size() < 16) own.push_back(mem.alloc_string("the game's own", "test"));
		uint32_t first = uint32_t(call(engine, 0xb, {0, kName}));
		check(std::string(mem.cstr(first)) == "ASUKA", "a character's name can be read");
		for (uint32_t p : own) check(std::string(mem.cstr(p)) == "the game's own", "a second start leaves the game's memory alone");

		uint32_t hidden = uint32_t(call(engine, 0xb, {1, kDisplayName}));
		check(std::string(mem.cstr(hidden)) != "KYOU", "a hidden character's name is not shown");
		check(uint32_t(call(engine, 0xb, {0, kName})) == first, "asking again gives the same string");
		check(std::string(mem.cstr(first)) == "ASUKA", "a string stays while others are asked for");
		engine.sound.voice_info().characters[1].flag = false;
		check(std::string(mem.cstr(uint32_t(call(engine, 0xb, {1, kDisplayName})))) == "KYOU",
		      "the name shows once the character has been heard");
	}
}

void bad_addresses(const std::string &saves) {
	const uint32_t kNowhere = 0x0f000000u;  // below the scripts' memory
	HostPlatform platform(saves);
	ore::Engine engine(platform, {});
	ore::register_system_natives(engine);
	ore::VmMemory &mem = engine.vm.mem();
	uint32_t text = mem.alloc_string(std::string(5000, 'x'));

	call(engine, 0x39, {kNowhere, text});
	check(mem.faulted() && mem.fault_addr() == kNowhere, "a long string to a bad address raises the fault");
	mem.clear_fault();

	uint32_t good = mem.alloc(8192, "destination");
	strcpy(reinterpret_cast<char *>(mem.host(good, 32)), "still here");
	check(call(engine, 0x4e, {good, kNowhere, 5000}) == 0 && mem.faulted(), "a copy from a bad address raises the fault");
	check(std::string(mem.cstr(good)) == "still here", "and leaves its destination as it was");
	mem.clear_fault();
	check(call(engine, 0x4e, {kNowhere, text, 5000}) == 0 && mem.faulted(), "a copy to a bad address raises the fault");
	mem.clear_fault();
	check(call(engine, 0x4e, {good, text, 5000}) == 1 && !mem.faulted(), "a good copy is made");
	check(memcmp(mem.host(good, 5000), mem.host(text, 5000), 5000) == 0, "and is whole");
}

void failed_saves(const std::string &saves) {
	HostPlatform platform(saves);
	ore::Engine engine(platform, {});
	engine.init_options();
	struct Ring { int bank, next, last, first, count; };
	for (Ring r : {Ring{11, 0xedc, 0xee0, 5, 5}, Ring{10, 0xedb, 0xedf, 0, 10}}) {
		for (int i = 0; i < r.count + 2; ++i) check(engine.save_game(r.bank, -1) == 0, "a save of the ring is written");
		check(engine.opt8(r.last) == r.first + 1 && engine.opt8(r.next) == r.first + 2, "the ring has gone round");
		std::filesystem::rename(saves, saves + ".away");
		check(engine.save_game(r.bank, -1) == 2, "a save that cannot be written is reported");
		std::filesystem::rename(saves + ".away", saves);
		check(engine.opt8(r.last) == r.first + 1 && engine.opt8(r.next) == r.first + 2,
		      "and leaves the ring at the newest save");
		check(engine.save_game(r.bank, -1) == 0 && engine.opt8(r.last) == r.first + 2, "the next one takes the same place");
	}
}

void effect_names() {
	std::set<std::string> asked;
	std::set<std::string> archive;
	ore::AudioMixer mixer;
	ore::SoundManager sound(mixer, [&](const std::string &name, std::vector<uint8_t> &out) {
		asked.insert(name);
		out.assign(16, 0);
		return archive.count(name) != 0;
	});
	auto opens = [&](const char *name) { return sound.obj_new_stream(name, "") != 0; };
	archive = {"SE\\SE023.OGG", "SE\\SE007.OGG", "SE\\SE051.OGG"};
	check(opens("SE\\SE23.OGG"), "SE23 is found as SE023");
	check(opens("se\\se7.ogg"), "one digit and small letters too");
	check(opens("SE\\SE051.OGG"), "a name that is there is taken as it is");
	asked.clear();
	for (const char *name : {"SE\\SE99.OGG", "SE\\SE999.OGG", "SE\\SE23.WAV", "SE\\SE.OGG", "SE\\SE2A.OGG", "BGM\\SE23.OGG"})
		check(!opens(name), "another missing file stays missing");
	check(asked.count("SE\\SE099.OGG") == 1 && asked.size() == 7, "and only the effect's number is tried a second time");
}

}  // namespace

int main() {
	char folder[] = "/tmp/ore-guards-XXXXXX";
	if (!mkdtemp(folder)) return 2;
	const std::string saves = std::string(folder) + "/saves";
	std::filesystem::create_directory(saves);
	voice_strings(saves);
	bad_addresses(saves);
	failed_saves(saves);
	effect_names();
	std::filesystem::remove_all(folder);
	if (g_ok) printf("runtime_guards: %d checks passed\n", g_checks);
	return g_ok ? 0 : 1;
}
