/* Stand-in for the authenticated request boundary only. Not installed. */
#define _GNU_SOURCE
#define GS_DDNS_WEB 1
#include "center_api.h"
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
    if(!center&&(n<7||n>=sizeof(input)||(memcmp(input,"volume:",7)&&memcmp(input,"ddns:",5))))return 1;
    FILE *body=fmemopen(input,n,"r");
    if(!body)return 1;
    gs_input(NULL,body,n,NULL);
    fclose(body);
    gs_output(NULL,stdout);
    return 0;
}
