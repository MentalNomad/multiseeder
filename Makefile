CXX ?= g++
CXXSTD ?= -std=c++11

WARNFLAGS := -Wall -Wextra -Wpedantic -Wformat=2 -Wshadow -Wconversion
SUPPRESS := -Wno-unused-parameter -Wno-sign-compare -Wno-reorder -Wno-comment

HARDEN_CXXFLAGS := -O2 -g0 -D_FORTIFY_SOURCE=2 -fstack-protector-strong -fPIE
HARDEN_LDFLAGS := -pie -Wl,-z,relro -Wl,-z,now

CXXFLAGS ?= $(CXXSTD) $(HARDEN_CXXFLAGS) $(WARNFLAGS) $(SUPPRESS)
LDFLAGS ?= $(HARDEN_LDFLAGS)

LDLIBS := -lcrypto -lcurl -lconfig++ -lncurses -pthread

OBJS := dns.o bitcoin.o netbase.o protocol.o db.o main.o util.o validation.o

.PHONY: all clean

all: multiseed

multiseed: $(OBJS)
	$(CXX) $(LDFLAGS) -o $@ $(OBJS) $(LDLIBS)

%.o: %.cpp *.h
	$(CXX) $(CXXFLAGS) -pthread -c -o $@ $<

clean:
	rm -f $(OBJS) multiseed
