/* Disposable guest only. Force a small anonymous working set to the test
 * file without exhausting memory. Verify both kernel counters and contents. */
#define _GNU_SOURCE
#include <stdio.h>
#include <fcntl.h>
#include <errno.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

static unsigned long counter(const char *key){
    FILE *file=fopen("/proc/vmstat","r");
    if(!file)exit(1);
    char name[96];
    unsigned long value;
    while(fscanf(file,"%95s %lu",name,&value)==2){
        if(!strcmp(name,key)){fclose(file);return value;}
    }
    exit(1);
}
int main(void){
    char args[1024];
    FILE *cmd=fopen("/proc/cmdline","r");
    if(getppid()!=1||!cmd||!fgets(args,sizeof(args),cmd)||!strstr(args,"gs7_usb_fixture=1"))return 1;
    fclose(cmd);
    int fd=open("/cg/probe/cgroup.procs",O_WRONLY);
    if(fd<0||write(fd,"0",1)!=1||close(fd))return 5;
    size_t size=4*1024*1024;
    uint32_t *buf=mmap(NULL,size,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
    if(buf==MAP_FAILED)return 2;
    unsigned long reads=counter("pswpin"),writes=counter("pswpout");
    for(size_t i=0;i<size/4;i++)buf[i]=(uint32_t)i*2654435761U;
    if(madvise(buf,size,MADV_PAGEOUT))return 3;
    for(int i=0;i<50&&counter("pswpout")==writes;i++)usleep(100000);
    usleep(250000);
    /* Reclaim otherwise resident swap cache within this single process group. */
    fd=open("/cg/probe/memory.reclaim",O_WRONLY);
    if(fd<0)return 6;
    if(write(fd,"4M",2)!=2&&errno!=EAGAIN)return 7;
    close(fd);
    for(size_t i=0;i<size/4;i++)if(buf[i]!=(uint32_t)i*2654435761U)return 4;
    unsigned long in=counter("pswpin")-reads,out=counter("pswpout")-writes;
    printf("VM page counters: pswpin=%lu pswpout=%lu, verified %zu bytes\n",in,out,size);
    return !in||!out;
}
