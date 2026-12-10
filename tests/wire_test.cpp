#include "../firmware/common/wire.hpp"
#include <cassert>
#include <iostream>
int main() {
    using namespace siot;
    assert(crc32("123456789")==0xcbf43926u);
    Frame a; a.session=123;a.seq=1;a.kind="SOUND";a.payload="{\"uptime_ms\":1000,\"dbfs\":-42.5,\"valid\":true}";
    auto line=encode(a); Frame b;
    assert(decode(line,b)&&b.payload==a.payload&&b.session==a.session);
    auto bad=line;bad[5]^=1;assert(!decode(bad,b));
    auto overflow=std::string("W1|4294967296|1|PING|{}");
    char overflow_crc[9];std::snprintf(overflow_crc,sizeof(overflow_crc),"%08X",crc32(overflow));
    assert(!decode(overflow+"|"+overflow_crc,b)); // Valid CRC reaches the integer-range check.
    Frame max;max.session=0xffffffffu;max.seq=0xffffffffu;max.kind="PING";max.payload="{}";
    assert(decode(encode(max),b)&&b.session==max.session&&b.seq==max.seq);
    Decoder d; int count=0; for(char c:std::string(400,'X')+"\n"+line+line)count+=d.feed(c,b); assert(count==2);
    OrderedCommands q;q.bind(123);assert(q.accept(a));assert(!q.accept(a));
    a.seq=2;assert(q.accept(a));a.seq=1;assert(!q.accept(a));a.session=124;assert(!q.accept(a));
    a.payload="unsafe|delimiter";assert(encode(a).empty());
    a.session=123;a.seq=3;assert(!q.accept(a));
    a.payload="{}";assert(q.accept(a)); // Rejected invalid input must not consume a sequence.
    std::cout<<line;
}
