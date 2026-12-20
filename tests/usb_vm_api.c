/* Stand-in for the authenticated request boundary only. Not installed. */
#define _GNU_SOURCE
#define GS_DDNS_WEB 1
#include "center_api.h"
#ifdef GS_UPTIME_BYTES11
static int plugin_request(const char *input,size_t n){
    static const char *const allowed[]={
        GS_ROLLBACK,GS_UPTIME_ROLLBACK,"remove:memcheck",GS_UPTIME_REMOVE,
        "preferences:status","preferences:set memcheck GiB","preferences:set uptime compact",
        "preferences:restore MD GC","preferences:restore GC MD"
    };
    for(size_t i=0;i<sizeof(allowed)/sizeof(allowed[0]);i++)
        if(n==strlen(allowed[i])&&!memcmp(input,allowed[i],n))return 1;
    /* gs_input and gs_package_request still validate the actual bytes. */
#define PACKAGE(prefix,bytes) (n==sizeof(prefix)-1+(bytes)&&!memcmp(input,prefix,sizeof(prefix)-1))
    return PACKAGE(GS_INSTALL,GS_BYTES)||PACKAGE(GS_UPGRADE,GS_BYTES11)||
           PACKAGE(GS_REPAIR,GS_BYTES)||PACKAGE(GS_UPTIME_INSTALL,GS_UPTIME_BYTES)||
           PACKAGE(GS_UPTIME_UPGRADE,GS_UPTIME_BYTES11)||PACKAGE(GS_UPTIME_REPAIR,GS_UPTIME_BYTES11);
#undef PACKAGE
}
#endif

int main(void){
    static char input[GS_DDNS_MAX_BODY+1];
    char cmdline[1024];
    FILE *cmd=fopen("/proc/cmdline","r");
    if(!cmd||!fgets(cmdline,sizeof(cmdline),cmd)||!strstr(cmdline,"gs7_usb_fixture=1"))return 1;
    fclose(cmd);
    size_t n=fread(input,1,sizeof(input),stdin);
    int center=(n==6&&!memcmp(input,"status",6))||
               (n==10&&!memcmp(input,"on:storage",10))||
               (n==11&&!memcmp(input,"off:storage",11))||
               (n==sizeof("settings:restore 11111 10101")-1&&
                (!memcmp(input,"settings:restore 11111 10101",n)||
                 !memcmp(input,"settings:restore 11111 11111",n)||
                 !memcmp(input,"settings:restore 10101 11111",n)));
#ifdef GS_UPTIME_BYTES11
    center=center||plugin_request(input,n);
#endif
#ifdef GS_SMART_BYTES
    /* gs_input accepts only fixed sdns operations and bounded binary chunks. */
    center=center||(n>=7&&n<sizeof(input)&&!memcmp(input,"sdns:",5));
#endif
#ifdef GS_FILTER_EMPTY
    center=center||(n>=11&&n<sizeof(gs_op)&&!memcmp(input,"filter:",7));
#endif
    if(!center&&(n<7||n>=sizeof(input)||(memcmp(input,"volume:",7)&&memcmp(input,"ddns:",5))))return 1;
    FILE *body=fmemopen(input,n,"r");
    if(!body)return 1;
    gs_input(NULL,body,n,NULL);
    fclose(body);
    gs_output(NULL,stdout);
    return 0;
}
