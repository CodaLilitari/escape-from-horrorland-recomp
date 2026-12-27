/* SPDX-License-Identifier: MIT
 * Windows x86 comparison host.
 * The startup observation ends at the entrance to WinMain, before its body.
 */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <bcrypt.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "native32.h"
#include "recomp_trace.h"

#ifndef RECOMP_TRACE
#error The startup boundary requires the PCRecomp function entry tracer
#endif

#include "profile.h"

#define VA(p) ((uint32_t)(uintptr_t)(p))

recomp_func_t recomp_lookup_manual(uint32_t va) {
    (void)va;
    return NULL;
}

static void stop(int result) {
    recomp_trace_flush();
    fflush(NULL);
    ExitProcess(result);
}

static int check_dispatch(void) {
    if (recomp_dispatch_count != NUM_ENTRIES) return 0;
    uint32_t prev = 0;
    for (uint32_t i = 0; i < recomp_dispatch_count; ++i) {
        const recomp_dispatch_entry_t *e = &recomp_dispatch_table[i];
        if (e->address <= prev || !e->func || recomp_lookup(e->address) != e->func) return 0;
        prev = e->address;
    }
    return recomp_lookup(GAME_ENTRY) && recomp_lookup(GAME_WINMAIN);
}

/* Keep this read handle open without write sharing while the runtime maps
 * the image. The host only accepts the exact revision used at build time. */
static HANDLE verify_file(const char *file,DWORD required,const char *sha) {
    HANDLE f = CreateFileA(file, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
    if (f == INVALID_HANDLE_VALUE) return f;
    DWORD size = GetFileSize(f, NULL), got = 0;
    unsigned char hash[32];
    char hex[65];
    unsigned char *data = size == required ? malloc(size) : NULL;
    BCRYPT_ALG_HANDLE alg = NULL;
    int ok = data && ReadFile(f, data, size, &got, NULL) && got == size &&
        BCryptOpenAlgorithmProvider(&alg, BCRYPT_SHA256_ALGORITHM, NULL, 0) == 0 &&
        BCryptHash(alg, NULL, 0, data, size, hash, sizeof hash) == 0;
    if (alg) BCryptCloseAlgorithmProvider(alg, 0);
    free(data);
    if (ok) {
        for (int i = 0; i < 32; ++i) sprintf(hex + i*2, "%02x", hash[i]);
        if (strcmp(hex, sha) == 0) return f;
    }
    CloseHandle(f);
    return INVALID_HANDLE_VALUE;
}

static HANDLE verified_input(void) {
    return verify_file(GAME_FILE,GAME_SIZE,GAME_SHA);
}

static unsigned hits;
static void on_entry(uint32_t va) {
    ++hits;
    if ((hits == 1 && va != GAME_ENTRY) || hits > 1000000) stop(7);
    if (va == GAME_WINMAIN) {
        printf("{\"game\":\"%s\",\"entry\":%u,\"winmain\":%u,\"calls\":%u,"
               "\"dispatch\":%u,\"video_imports\":%u}\n", GAME_ID, GAME_ENTRY,
               GAME_WINMAIN, hits, recomp_dispatch_count, (unsigned)VIDEO_COUNT);
        stop(0);
    }
}

static int startup(void) {
    HANDLE file = verified_input();
    if (file == INVALID_HANDLE_VALUE) {
        fprintf(stderr, "Expected matching %s under the work directory\n", GAME_FILE);
        return 5;
    }
    uint32_t span = native32_map(GAME_FILE, IMAGE_BASE);
    CloseHandle(file);
    if (!span) return 6;
    native32_set_command_line(GAME_FILE);
    if (native32_bind(IMAGE_BASE, video_imports, VIDEO_COUNT) != 0) return 8;
    recomp_trace_extra = on_entry;
    native32_call_guest(GAME_ENTRY, 0, NULL);
    fputs("Startup returned before WinMain\n", stderr);
    return 9;
}

/* The only inputs are the fixed functions below and their test arguments.
 * Each call gets a clean stack. Runs only translated functions. */
static int probes(void) {
    char line[196];
    while (fgets(line, sizeof line, stdin)) {
        uint32_t stack[2048] = {0};
        uint32_t *sp = stack + 1536;
        sp[0] = RECOMP_RETADDR;
        g_eax = g_ebx = g_ecx = g_edx = g_esi = g_edi = g_ebp = 0;
        g_flag_k = g_flag_a = g_flag_b = g_flag_cf = 0;
        g_esp = VA(sp);
        uint32_t va;
        /* C string argument, cdecl. Restrict the size and recursion depth. */
        if (line[1] != ' ' || (line[0] != 'h' && line[0] != 'x')) return 2;
        va = line[0] == 'h' ? 0x41B2D0u : 0x41B270u;
        char *s = line + 2;
        s[strcspn(s, "\r\n")] = 0;
        if (strlen(s) > 64) return 2;
        /* The game expects a hexadecimal argument to its parser, including
         * name suffixes introduced with 0x. Reject other tokens up front. */
        const char *digits = line[0] == 'x' ? s : NULL;
        if (!digits) {
            for (const char *p = s; p; ) {
                if (!strncmp(p, "0x", 2)) { digits = p + 2; break; }
                p = strchr(p, '_');
                if (p) ++p;
            }
        }
        if (digits && digits[strspn(digits, "0123456789abcdefABCDEF")]) return 2;
        sp[1] = VA(s);
        recomp_func_t fn = recomp_lookup(va);
        if (!fn) return 4;
        fn();
        printf("%08x %08x %u\n", va, g_eax, g_esp - VA(sp));
    }
    recomp_trace_flush();
    return ferror(stdin) ? 13 : 0;
}

#include "run.h"

int main(int argc, char **argv) {
    if (argc>1 && (!strcmp(argv[1],"--play") || !strcmp(argv[1],"--retail"))) return play(argc,argv);
    if ((argc != 2 && argc != 4) ||
        (strcmp(argv[1], "--startup") && strcmp(argv[1], "--probe")) ||
        (argc == 4 && strcmp(argv[2], "--trace"))) return 2;
    int probe = !strcmp(argv[1], "--probe");
    if (!probe && !native32_hold_image(GAME_FILE, IMAGE_BASE)) return 6;
    if (!SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_SYSTEM32)) return 10;
    native32_init();
    if (!check_dispatch()) return 3;
    if (argc == 4) {
        char *args[] = {argv[0], "--calltrace", argv[3]};
        if (recomp_trace_arg(3, args, 1) != 2) return 12;
    }
    return probe ? probes() : startup();
}
