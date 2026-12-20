/* Only create a volume on MTD RAM in our private guest. */
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/ioctl.h>
#include <mtd/ubi-user.h>

static int matches(const char *path,const char *text){
    char s[512];
    FILE *f=fopen(path,"r");
    if(!f)return 0;
    int ok=fgets(s,sizeof(s),f)&&strstr(s,text);
    fclose(f);
    return ok;
}
int main(void){
    if(getppid()!=1||!matches("/proc/cmdline","gs7_usb_fixture=1")||
       !matches("/sys/class/ubi/ubi0/mtd_num","0\n")||
       !matches("/sys/class/mtd/mtd0/name","mtdram test device"))return 1;
    struct ubi_mkvol_req req={.vol_id=0,.alignment=1,.bytes=32*1024*1024,
        .vol_type=UBI_DYNAMIC_VOLUME,.name_len=4,.name="jffs"};
    int fd=open("/dev/ubi0",O_RDWR);
    if(fd<0||ioctl(fd,UBI_IOCMKVOL,&req)<0){perror("mkvol");return 2;}
    return close(fd)!=0;
}
