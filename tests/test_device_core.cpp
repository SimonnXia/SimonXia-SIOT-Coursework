#include "../firmware/device_ai/core.hpp"
#include <cassert>
#include <iostream>
#include <vector>
using namespace device;
int main(){
 Debounce d;assert(!d.update(true,0));assert(!d.update(false,20));assert(!d.update(true,30));assert(!d.update(true,69));assert(d.update(true,70)&&d.stable);assert(!d.update(true,90));std::cout<<"PASS debounce rejects bounce and emits one edge\n";
 assert(step(90,180,.02f)>90.79f&&step(90,180,.02f)<90.81f);assert(step(90,90.1,.02f)==90.1f);std::cout<<"PASS slew limit and no overshoot\n";
 auto b=bounded({0,180},60,120,65,115);assert(b.yaw==60&&b.pitch==115);std::cout<<"PASS calibrated bounds\n";
 Pose p;uint32_t hold;assert(emotion("sad",p,hold)&&p.pitch==60&&hold==1500);assert(emotion("crying",p,hold)&&p.pitch==45&&hold==2000);assert(!emotion("neutral",p,hold));std::cout<<"PASS documented emotion recognition\n";
 assert(crc32("123456789",9)==0xcbf43926);std::cout<<"PASS standard CRC32 vector\n";
 SoundWindow w;std::vector<int16_t> pcm(1600,10000);int count=0;w.feed(pcm.data(),pcm.size(),1,16000,100,true,[&](Feature f){assert(f.valid&&f.dbfs==-120);++count;});assert(count==1);std::cout<<"PASS DC removal\n";
 for(int i=0;i<1600;++i)pcm[i]=int16_t(16384*std::sin(2*3.141592653589793*1000*i/16000));w.feed(pcm.data(),1600,1,16000,200,true,[&](Feature f){assert(f.valid&&std::abs(f.dbfs+9.031)<.02);});std::cout<<"PASS known sine RMS\n";
 pcm[0]=32767;w.feed(pcm.data(),1600,1,16000,300,true,[&](Feature f){assert(!f.valid);});w.feed(pcm.data(),1600,1,16000,400,false,[&](Feature f){assert(!f.valid);});std::cout<<"PASS clipping and context masks\n";
 w.reset();count=0;w.feed(pcm.data(),800,1,16000,500,true,[&](Feature){++count;});w.feed(pcm.data(),800,1,16000,1000,true,[&](Feature){++count;});assert(count==0);std::cout<<"PASS discontinuous windows reset\n";
}
