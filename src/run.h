/* SPDX-License-Identifier: MIT
 * Private x86 test process. Both modes share all platform adapters.
 * The Windows CD supplies the video driver in both modes. */
#include <share.h>
#include <unknwn.h>
#include <commctrl.h>
void draw_init(void);
int draw_snapshot(const char *);
void draw_present(HWND);

HRESULT WINAPI game_DirectDrawCreate(GUID *,void **,IUnknown *);

static int original;
static int visible;
static volatile LONG scripted;
static char captures[MAX_PATH];
static HWND volatile window;
static volatile LONG pointer = MAKELONG(310,240);
static volatile BYTE pressed[256];
static char install[MAX_PATH];
DWORD game_clock(void) { return GetTickCount(); }
static FILE *plan;
static char media[MAX_PATH];

static char exe_path[MAX_PATH];
static UINT WINAPI game_drive(LPCSTR root) {
    if (root && !_strnicmp(install,root,2)) return DRIVE_CDROM;
    return GetDriveTypeA(root);
}
static BOOL WINAPI game_cwd(LPCSTR root) {
    char full[MAX_PATH];
    DWORD len=GetFullPathNameA(root,sizeof full,full,NULL);
    size_t rootlen=strlen(install)-1;
    if (!len || len>=sizeof full || _strnicmp(install,full,rootlen) ||
          (full[rootlen] && full[rootlen]!='\\')) {
        SetLastError(ERROR_PATH_NOT_FOUND);
        return FALSE;
    }
    return SetCurrentDirectoryA(root);
}
static DWORD WINAPI game_path(HMODULE module,LPSTR out,DWORD n) {
    if (module && (uintptr_t)module!=IMAGE_BASE && module!=GetModuleHandleA(NULL))
        return GetModuleFileNameA(module,out,n);
    if (!n || n<=strlen(exe_path)) {SetLastError(ERROR_INSUFFICIENT_BUFFER);return n;}
    strcpy(out,exe_path);
    return (DWORD)strlen(out);
}
static int WINAPI metric(int n) {
    if (n==SM_CXSCREEN) return 640;
    if (n==SM_CYSCREEN) return 480;
    return GetSystemMetrics(n);
}
static LONG WINAPI reg_delete(HKEY key,LPCSTR name) { return ERROR_SUCCESS; }
/* Assets can be shared with an existing read-only import. Keep the game's
 * mutable files under this build, never under the EXE or data directories. */
static int writable(const char *name) {
    char full[MAX_PATH];
    size_t n=strlen(install);
    DWORD len=GetFullPathNameA(name,sizeof full,full,NULL);
    if (!len || len>=sizeof full || _strnicmp(install,full,n)) return 0;
    const char *rel=full+n;
    if (strchr(rel,':') || !_strnicmp(rel,"input\\",6) || !_strnicmp(rel,"data\\",5) ||
        !_strnicmp(rel,"build\\",6) || !_stricmp(rel,"ALL.SCR")) return 0;
    if (strchr(rel,'\\')) return 0;
    DWORD attrs=GetFileAttributesA(full);
    return attrs==INVALID_FILE_ATTRIBUTES || !(attrs&FILE_ATTRIBUTE_REPARSE_POINT);
}
static BOOL WINAPI local_delete(LPCSTR path) {
    if (writable(path)) return DeleteFileA(path);
    SetLastError(ERROR_ACCESS_DENIED);
    return FALSE;
}
static HANDLE WINAPI local_create_file(LPCSTR file,DWORD access,DWORD share,
    LPSECURITY_ATTRIBUTES sa,DWORD action,DWORD attr,HANDLE template_file) {
    char mapped[MAX_PATH];
    const char *base=strrchr(file,'\\');
    base=base?base+1:file;
    if (action==OPEN_EXISTING && !(access&GENERIC_WRITE) &&
        (!_stricmp(base,"disk1.cfs") || !_stricmp(base,"disk2.cfs"))) {
        if (strlen(media)>sizeof mapped-20) return INVALID_HANDLE_VALUE;
        strcpy(mapped,media);
        strcat(mapped,"data\\");
        strcat(mapped,base);
        file=mapped;
    }
    if ((action!=OPEN_EXISTING || (access&(GENERIC_WRITE|GENERIC_ALL|DELETE|FILE_WRITE_DATA|FILE_APPEND_DATA)) ||
            (attr&FILE_FLAG_DELETE_ON_CLOSE)) && !writable(file)) {
        SetLastError(ERROR_ACCESS_DENIED);
        return INVALID_HANDLE_VALUE;
    }
    HANDLE result=CreateFileA(file,access,share,sa,action,attr,template_file);
    DWORD error=GetLastError();
    if (result==INVALID_HANDLE_VALUE) fprintf(stderr,"[file] %s (%lu)\n",file,error);
    SetLastError(error);
    return result;
}

static LONG WINAPI reg_open(HKEY parent,LPCSTR key,DWORD flags,REGSAM access,PHKEY result) {
    *result = (HKEY)(uintptr_t)0x111111;
    return ERROR_SUCCESS;
}
static LONG WINAPI reg_create(HKEY parent,LPCSTR key,PHKEY result) { return reg_open(parent,key,0,0,result); }
static LONG WINAPI reg_close(HKEY key) { return 0; }
static LONG WINAPI reg_set(HKEY key,LPCSTR name,DWORD r,DWORD t,const BYTE *v,DWORD n) { return 0; }
static LONG WINAPI reg_get(HKEY key,LPCSTR name,DWORD *r,DWORD *type,BYTE *data,DWORD *size) {
    DWORD zero = 0, kind = REG_SZ;
    const void *src;
    if (!name || !size) return ERROR_FILE_NOT_FOUND;
    if (!_stricmp(name,"Data Drive")) src=install;
    else if (!_stricmp(name,"Installed Directory")) src=install;
    else if (!_stricmp(name,"PID")) src = "PCRecomp";
    else if (!_stricmp(name,"InstallType")) { kind = REG_DWORD; src = &zero; }
    else return ERROR_FILE_NOT_FOUND;
    DWORD n = kind == REG_SZ ? (DWORD)strlen(src)+1 : 4;
    if (type) *type = kind;
    DWORD cap = *size;
    *size = n;
    if (data && cap < n) return ERROR_MORE_DATA;
    if (data) memcpy(data,src,n);
    return 0;
}

/* The game can consume a window close without ever returning from the
 * simulation. Ask on our own visible top-level window, even during startup.
 * The private tests have their own shutdown protocol. */
static LRESULT CALLBACK player_frame(HWND h, UINT msg, WPARAM w, LPARAM l, UINT_PTR id, DWORD_PTR ref) {
    (void)ref;
    if (msg==WM_CLOSE || (msg==WM_SYSCOMMAND && (w&0xfff0)==SC_CLOSE)) {
        if (MessageBoxA(h,"Close the game? Unsaved progress will be lost.",
                        "PCRecomp",MB_YESNO|MB_ICONQUESTION|MB_DEFBUTTON2)==IDYES)
            ExitProcess(0);
        return 0;
    }
    if (msg==WM_NCDESTROY) RemoveWindowSubclass(h,player_frame,id);
    return DefSubclassProc(h,msg,w,l);
}

static HWND WINAPI make_window(DWORD ex,LPCSTR cls,LPCSTR title,DWORD style,int x,int y,int w,int h,
                               HWND parent,HMENU menu,HINSTANCE app,LPVOID param) {
    RECT box = {0,0,640,480};
    DWORD frame = WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX;
    AdjustWindowRect(&box,frame,FALSE);
    HWND result = CreateWindowExA(0,cls,title,frame,CW_USEDEFAULT,CW_USEDEFAULT,
        box.right-box.left,box.bottom-box.top,parent,menu,app,param);
    fprintf(stderr,"[window] %p (%lu)\n",result,result ? 0 : GetLastError());
    if (result && visible && !parent && !SetWindowSubclass(result,player_frame,1,0))
        fputs("[window] close control unavailable\n",stderr);
    if (result && !parent) {
        window = result;
        if (visible) ShowWindow(result,SW_SHOWNORMAL);
    }
    return result;
}
static BOOL WINAPI get_rect(HWND h,RECT *r) { return SetRect(r,0,0,640,480); }
/* The guest's desktop is exactly the 640 x 480 client area. */
static BOOL WINAPI local_screen(HWND h,POINT *pos) {
    if (h==window) return TRUE;
    return ClientToScreen(h,pos);
}
static BOOL WINAPI no_pos(HWND h,HWND z,int x,int y,int w,int ht,UINT flags) { return TRUE; }
static BOOL WINAPI no_enum(WNDENUMPROC fn,LPARAM p) { return TRUE; }
static BOOL WINAPI no_priority(HANDLE h,DWORD n) { return TRUE; }
static BOOL WINAPI release_mouse(void) { return scripted ? TRUE : ReleaseCapture(); }
static HWND WINAPI capture_mouse(HWND h) { return scripted ? NULL : SetCapture(h); }
static int WINAPI no_hide(BOOL show) { return show ? 1 : -1; }
static HWND WINAPI foreground(void) { return scripted ? window : GetForegroundWindow(); }
static BOOL active(void) { return window && GetForegroundWindow() == window; }
static BOOL WINAPI cursor(POINT *p) {
    if (scripted) {
        LONG xy = pointer;
        p->x = (SHORT)LOWORD(xy); p->y = (SHORT)HIWORD(xy);
        return TRUE;
    }
    if (!active()) { p->x=320; p->y=240; return TRUE; }
    return GetCursorPos(p) && ScreenToClient(window,p);
}
static BOOL WINAPI set_cursor(int x,int y) { if (scripted) pointer = MAKELONG(x,y); return TRUE; }
static SHORT WINAPI key_state(int k) {
    if (!scripted) return active() ? GetKeyState(k) : 0;
    return (unsigned)k < 256 && pressed[k] ? (SHORT)0x8000 : 0;
}
static SHORT WINAPI async_state(int k) { return scripted ? key_state(k) : (active() ? GetAsyncKeyState(k) : 0); }
static BOOL WINAPI no_clipboard(HWND w) { return FALSE; }
static int WINAPI message(HWND w,LPCSTR text,LPCSTR caption,UINT flags) {
    if (visible) return MessageBoxA(w,text,caption,flags & ~MB_TOPMOST);
    fprintf(stderr,"[dialog] %s - %s (%u)\n",caption,text,flags);
    stop(21);
    return IDCANCEL;
}
HRESULT WINAPI game_DirectSoundCreate(GUID *,void **,IUnknown *);
static FARPROC WINAPI game_proc(HMODULE lib,LPCSTR name) {
    if ((uintptr_t)name>65535) {
        if (!strcmp(name,"DirectDrawCreate")) return (FARPROC)game_DirectDrawCreate;
        if (!strcmp(name,"DirectSoundCreate")) return (FARPROC)game_DirectSoundCreate;
    }
    return GetProcAddress(lib,name);
}
#include "codec.h"
static void hooks(void) {
#define BIND(n,f) native32_redirect(#n,(void *)(f))
    BIND(GetProcAddress,game_proc);
    BIND(ICLocate,codec_locate);
    BIND(GetSystemMetrics,metric); BIND(GetDriveTypeA,game_drive);
    BIND(RegDeleteValueA,reg_delete);
    BIND(CreateFileA,local_create_file); BIND(DeleteFileA,local_delete);
    BIND(SetCurrentDirectoryA,game_cwd); BIND(GetModuleFileNameA,game_path);
    BIND(RegOpenKeyExA,reg_open); BIND(RegCreateKeyA,reg_create); BIND(RegCloseKey,reg_close);
    BIND(RegSetValueExA,reg_set); BIND(RegQueryValueExA,reg_get);
    BIND(CreateWindowExA,make_window); BIND(GetWindowRect,get_rect); BIND(SetWindowPos,no_pos);
    BIND(EnumWindows,no_enum); BIND(SetPriorityClass,no_priority);
    BIND(ClientToScreen,local_screen); BIND(GetCursorPos,cursor); BIND(SetCursorPos,set_cursor);
    BIND(SetCapture,capture_mouse); BIND(ReleaseCapture,release_mouse); BIND(ShowCursor,no_hide);
    BIND(GetForegroundWindow,foreground);
    BIND(OpenClipboard,no_clipboard);
    BIND(GetAsyncKeyState,async_state); BIND(GetKeyState,key_state);
    BIND(MessageBoxA,message); BIND(DirectDrawCreate,game_DirectDrawCreate); BIND(DirectSoundCreate,game_DirectSoundCreate);
    if (original) {
        BIND(VirtualAlloc,VirtualAlloc); BIND(VirtualProtect,VirtualProtect); BIND(VirtualQuery,VirtualQuery);
        BIND(RaiseException,RaiseException); BIND(RtlUnwind,GetProcAddress(GetModuleHandleA("kernel32.dll"),"RtlUnwind"));
    }
#undef BIND
}

static void play_entry(uint32_t va) {
    if (va == GAME_WINMAIN) {
        fprintf(stderr,"[lift] entered WinMain\n");
        recomp_trace_extra = NULL;
    }
}
static DWORD WINAPI game_thread(void *unused) {
    HANDLE file = verified_input();
    if (file == INVALID_HANDLE_VALUE) return 5;
    uint32_t span = native32_map(GAME_FILE,IMAGE_BASE);
    CloseHandle(file);
    if (!span || (original && !native32_set_native(IMAGE_BASE))) return 6;
    strcpy(exe_path,install);
    strcat(exe_path,"gb.exe");
    native32_set_command_line(exe_path);

    hooks();
    if (native32_bind(IMAGE_BASE,NULL,0)) return 8;
    fprintf(stderr,"[start] %s %s\n",GAME_ID,original ? "original x86" : "translated C");
    if (original) ((void (__cdecl *)(void))GAME_ENTRY)();
    else {
        recomp_trace_extra = play_entry;
        native32_call_guest(GAME_ENTRY,0,NULL);
    }
    return 0;
}
static void inject(UINT msg,WPARAM state,LPARAM pos) {
    if (!PostMessageA(window,msg,state,pos)) stop(17);
}

static int number(const char *word) {
    if (!*word || strlen(word)>5 || strspn(word,"0123456789")!=strlen(word)) return -1;
    return atoi(word);
}

/* Return a delay in ms, zero for the next action, or -1 for live handoff. */
static int next_action(void) {
    static UINT waiting,button;
    static int key_press;
    static LPARAM bits,xy;
    char line[512],op[32],path[MAX_PATH],first[40],second[32],extra;

    if (button) {
        pressed[button]=0;
        if (key_press) inject(WM_KEYUP,button,bits|0xc0000000);
        else inject(button==VK_RBUTTON ? WM_RBUTTONUP : WM_LBUTTONUP,0,xy);
        button=0;
        key_press=0;
        return 0;
    }
    if (waiting) {
        button=waiting;
        waiting=0;
        pressed[button]=1;
        inject(button==VK_RBUTTON ? WM_RBUTTONDOWN : WM_LBUTTONDOWN,
               button==VK_RBUTTON ? MK_RBUTTON : MK_LBUTTON,xy);
        return 160;
    }
    if (!fgets(line,sizeof line,plan)) {
        fputs("[test] missing end or handoff\n",stderr);
        stop(16);
    }
    if (!strchr(line,'\n') && !feof(plan)) stop(16);
    int fields=sscanf(line,"%31s %39s %31s %c",op,first,second,&extra);
    if (fields<1 || op[0]=='#') return 0;
    fprintf(stderr,"[test] %s",line);
    int x=fields>=2 ? number(first) : -1;
    int y=fields>=3 ? number(second) : -1;
    if (!strcmp(op,"handoff") && fields==1) {
        if (!visible) return 0;
        fclose(plan);
        InterlockedExchange(&scripted,0);
        fprintf(stderr,"[test] live input enabled\n");
        return -1;
    }
    if (!strcmp(op,"end") && fields==1) {
        fclose(plan);
        stop(visible ? 16 : 0);
    }
    if (!strcmp(op,"wait") && fields==2 && (unsigned)x<=60000) return x;
    if (!strcmp(op,"shot") && fields==2) {
        const char *tag=first;
        if (visible) return 0;
        if (strspn(tag,"abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-")!=strlen(tag)) stop(16);
        int len=snprintf(path,sizeof path,"%s%s.bmp",captures,tag);
        if (len<0 || len>=sizeof path || !draw_snapshot(path)) stop(19);
        return 0;
    }
    if (!strcmp(op,"key") && (fields==2 || (fields==3 && y>=20 && y<=5000)) && x>0 && x<256) {
        key_press=1;
        button=x;
        pressed[x]=1;
        bits=1|(MapVirtualKeyA(x,MAPVK_VK_TO_VSC)<<16);
        inject(WM_KEYDOWN,x,bits);
        return fields==3 ? y : 140;
    }
    if (fields==3 && (unsigned)x<640 && (unsigned)y<480 &&
        (!strcmp(op,"click") || !strcmp(op,"right") || !strcmp(op,"move"))) {
        pointer=xy=MAKELPARAM(x,y);
        inject(WM_MOUSEMOVE,0,xy);
        waiting=!strcmp(op,"move") ? 0 : (!strcmp(op,"right") ? VK_RBUTTON : VK_LBUTTON);
        return 180;
    }
    fputs("[test] invalid command\n",stderr);
    stop(16);
    return -1;
}
static DWORD WINAPI commands(void *unused) {
    while (!window) Sleep(25);
    int delay;
    while ((delay=next_action())>=0)
        if (delay) Sleep(delay);
    return 0;
}
static DWORD WINAPI deadline(void *arg) { Sleep(120000); if (scripted) ExitProcess(18); return 0; }
static LONG WINAPI fault(EXCEPTION_POINTERS *p) {
    if (p->ExceptionRecord->ExceptionCode != EXCEPTION_ACCESS_VIOLATION || p->ExceptionRecord->ExceptionInformation[0]==8) return EXCEPTION_CONTINUE_SEARCH;
    CONTEXT *r = p->ContextRecord;
    fprintf(stderr,"[fault] %08lx at %08lx addr %08lx eax %08lx ecx %08lx edx %08lx esi %08lx edi %08lx ebx %08lx\n",
      p->ExceptionRecord->ExceptionCode,r->Eip,p->ExceptionRecord->ExceptionInformation[1],r->Eax,r->Ecx,r->Edx,r->Esi,r->Edi,r->Ebx);
    if (!original) { native32_dump_icalls(8); recomp_dump_trace("game"); }
    return EXCEPTION_CONTINUE_SEARCH;
}
static int play(int argc,char **argv) {
    if (argc!=2 && (argc!=4 || (strcmp(argv[2],"--script") && strcmp(argv[2],"--handoff")))) return 2;
    original = !strcmp(argv[1],"--retail");
    scripted = argc==4;
    visible = !scripted || !strcmp(argv[2],"--handoff");
    if (!visible && !GetEnvironmentVariableA("NATIVE32_HEADLESS",NULL,0))
        return native32_headless();
    if (!native32_hold_image(GAME_FILE,IMAGE_BASE)) return 6;
    SetErrorMode(SEM_FAILCRITICALERRORS|SEM_NOGPFAULTERRORBOX|SEM_NOOPENFILEERRORBOX);
    if (!SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_SYSTEM32)) return 10;
    DWORD len=GetCurrentDirectoryA(sizeof install,install);
    if (!len || len>180) return 13;
    strcat(install,"\\");
    DWORD nmedia=GetEnvironmentVariableA("PCRECOMP_MEDIA",media,sizeof media);
    if (nmedia>=sizeof media-20) return 13;
    if (!nmedia) { strcpy(media,install); nmedia=(DWORD)strlen(install); }
    if (media[nmedia-1]!='\\') strcat(media,"\\");
    native32_init();
    AddVectoredExceptionHandler(0,fault);
    if (!check_dispatch()) return 3;
    draw_init();
    if (scripted) {
        char *filename = NULL;
        DWORD n = GetFullPathNameA(argv[3],sizeof captures,captures,&filename);
        if (!n || n>=sizeof captures || !filename) return 14;
        plan = _fsopen(captures,"r",_SH_DENYWR);
        *filename = 0;
        if (!plan || !CreateThread(NULL,0,deadline,NULL,0,NULL) ||
            !CreateThread(NULL,0,commands,NULL,0,NULL)) return 14;
    }
    HANDLE thread = CreateThread(NULL,8<<20,game_thread,NULL,STACK_SIZE_PARAM_IS_A_RESERVATION,NULL);
    if (!thread) return 15;
    while (WaitForSingleObject(thread,33)==WAIT_TIMEOUT) {
        if (window && visible) draw_present(window);
    }
    DWORD result;
    GetExitCodeThread(thread,&result);
    return scripted ? 20 : result;
}
