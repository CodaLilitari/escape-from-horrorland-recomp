/* Use only the original disc's checked Indeo decoder, per process.
 * No driver installation, system DLL search or registry association. */
#include <vfw.h>
static FARPROC indeo;
static HIC WINAPI codec_locate(DWORD type,DWORD handler,LPBITMAPINFOHEADER src,LPBITMAPINFOHEADER dst,WORD mode) {
    if (!src || !dst || type!=ICTYPE_VIDEO || (src->biCompression|0x2020)!=mmioFOURCC('i','v','3','2')
            || mode!=ICMODE_DECOMPRESS) return NULL;
    if (!indeo) {
        char path[MAX_PATH];
        strcpy(path,install);
        strcat(path,"input\\ir32_32.dll");
        HANDLE file = verify_file(path,193024,"e1c15930abfe709afd85568706c63055b9e7a5eb14c8b60b7b28e707aaf4805b");
        if (file==INVALID_HANDLE_VALUE) return NULL;
        HMODULE dll=LoadLibraryExA(path,NULL,LOAD_LIBRARY_SEARCH_SYSTEM32);
        CloseHandle(file);
        if (!dll) return NULL;
        indeo=GetProcAddress(dll,"DriverProc");
        if (!indeo) return NULL;
    }
    HIC h=ICOpenFunction(type,src->biCompression,mode,indeo);
    fprintf(stderr,"[video] iv32 %ldx%ld -> %ldx%ld h=%p\n",
            src->biWidth,src->biHeight,dst->biWidth,dst->biHeight,(void*)h);
    return h;
}
