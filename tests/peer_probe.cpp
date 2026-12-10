#include "bitcoin.h"
#include "db.h"
#include <cstdlib>
#include <iostream>
#include <pthread.h>

int TempMainThreadNumber = 0;
pthread_mutex_t mutex_mainthreadnumber = PTHREAD_MUTEX_INITIALIZER;
int cfg_protocol_version[SEEDER_COUNT] = {70016};
int cfg_init_proto_version[SEEDER_COUNT] = {209};
int cfg_min_peer_proto_version[SEEDER_COUNT] = {70016};
int cfg_caddr_time_version[SEEDER_COUNT] = {31402};
int cfg_wallet_port[SEEDER_COUNT] = {8338};
unsigned char cfg_message_start[SEEDER_COUNT][4] = {{0xe1, 0x47, 0x6d, 0x44}};
bool bCurrentBlockFromExplorer[SEEDER_COUNT] = {false};
long long int nCurrentBlock[SEEDER_COUNT] = {0};
std::string sAppName = "BTG peer probe";
std::string sForceIP = "a";

int main(int argc, char** argv) {
    if (argc != 2) return 2;
    CService peer("127.0.0.1", static_cast<unsigned short>(std::atoi(argv[1])), false);
    std::vector<CAddress> addresses;
    int ban = 0, version = 0, height = 0;
    bool insync = false;
    uint64_t services = 0;
    std::string subversion;
    TestNode(0, peer, ban, version, subversion, height, insync, &addresses, services);
    std::cout << "harvested=" << addresses.size() << std::endl;
    for (const CAddress& address : addresses)
        std::cout << address.ToStringIP() << std::endl;
    return 0;
}
