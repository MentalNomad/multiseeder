#include <iostream>
#include <pthread.h>
#include <string>

extern pthread_mutex_t mutex_mainthreadnumber;
extern std::string* configPaths[];
extern const char* mbox[];
extern "C" void* MainThread(void* arg);

int main(int argc, char** argv) {
    if (argc != 2) return 2;
    std::string config_path = argv[1];
    configPaths[0] = &config_path;
    int network = 0;
    MainThread(&network);
    if (pthread_mutex_trylock(&mutex_mainthreadnumber) != 0) {
        std::cerr << "FAIL: startup mutex retained on configuration error" << std::endl;
        return 1;
    }
    pthread_mutex_unlock(&mutex_mainthreadnumber);
    if (mbox[0] && std::string(mbox[0]) != "admin.example.org") {
        std::cerr << "FAIL: unexpected SOA mailbox" << std::endl;
        return 1;
    }
    if (mbox[0]) std::cout << "PASS: normalized mailbox" << std::endl;
    std::cout << "PASS: startup error released shared mutex" << std::endl;
    return 0;
}
