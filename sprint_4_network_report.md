# Sprint 4 – Network Verification Report
**Student:** Dustin Headington (DH) — CS 457  **Lab:** CML 1-Router Network Topology & Connectivity Verification

## 1. Topology
![Topology](images/topology.png)

| Node | Interface | IP Address | Source |
|---|---|---|---|
| DH-R1 | Gi0/0 | 192.168.255.7/24 | DHCP from ext-conn (NAT outside) |
| DH-R1 | Gi0/1 | 192.168.10.1/24 | Subnet A gateway |
| DH-R1 | Gi0/2 | 192.168.11.1/24 | Subnet B gateway |
| DH-R1 | Gi0/3 | 192.168.20.1/24 | Subnet C gateway |
| DH-Client1 | eth0 | 192.168.10.2/24 | DHCP (CLIENT1_POOL) |
| DH-Client2 | eth0 | 192.168.11.2/24 | DHCP (CLIENT2_POOL) |
| DH-Server | eth0 | 192.168.20.100/24 | Static, gw 192.168.20.1 |

## 2. Router R1 Configuration
```
hostname R1
ip routing
ip domain lookup
ip dns server
ip host server.headington.edu 192.168.20.100
ip dhcp excluded-address 192.168.10.1
ip dhcp excluded-address 192.168.11.1
ip dhcp pool CLIENT1_POOL
 network 192.168.10.0 255.255.255.0
 default-router 192.168.10.1
 dns-server 192.168.10.1
ip dhcp pool CLIENT2_POOL
 network 192.168.11.0 255.255.255.0
 default-router 192.168.11.1
 dns-server 192.168.11.1
interface GigabitEthernet0/0
 ip address dhcp
 ip nat outside
interface GigabitEthernet0/1
 ip address 192.168.10.1 255.255.255.0
 ip nat inside
interface GigabitEthernet0/2
 ip address 192.168.11.1 255.255.255.0
 ip nat inside
interface GigabitEthernet0/3
 ip address 192.168.20.1 255.255.255.0
 ip nat inside
access-list 1 permit 192.168.10.0 0.0.0.255
access-list 1 permit 192.168.11.0 0.0.0.255
access-list 1 permit 192.168.20.0 0.0.0.255
ip nat inside source list 1 interface GigabitEthernet0/0 overload
```

## 3. Router CLI Verification
### 3.1 `write memory`
```
R1#write memory
Building configuration...
[OK]
```

### 3.2 `show ip interface brief`
All four routed interfaces are **up/up**. Gi0/0 learned its address through DHCP from the External Connector.
```
R1#show ip int br
Interface              IP-Address      OK? Method Status                Protocol
GigabitEthernet0/0     192.168.255.7   YES DHCP   up                    up
GigabitEthernet0/1     192.168.10.1    YES TFTP   up                    up
GigabitEthernet0/2     192.168.11.1    YES TFTP   up                    up
GigabitEthernet0/3     192.168.20.1    YES TFTP   up                    up
NVI0                   unassigned      YES unset  up                    up
```

### 3.3 `show ip route`
All three LAN subnets appear as **Connected (C)** routes, so no static routes are needed between them. The default route goes out through the External Connector.
```
R1#show ip route
Gateway of last resort is 192.168.255.1 to network 0.0.0.0

S*    0.0.0.0/0 [254/0] via 192.168.255.1
      192.168.10.0/24 is variably subnetted, 2 subnets, 2 masks
C        192.168.10.0/24 is directly connected, GigabitEthernet0/1
L        192.168.10.1/32 is directly connected, GigabitEthernet0/1
      192.168.11.0/24 is variably subnetted, 2 subnets, 2 masks
C        192.168.11.0/24 is directly connected, GigabitEthernet0/2
L        192.168.11.1/32 is directly connected, GigabitEthernet0/2
      192.168.20.0/24 is variably subnetted, 2 subnets, 2 masks
C        192.168.20.0/24 is directly connected, GigabitEthernet0/3
L        192.168.20.1/32 is directly connected, GigabitEthernet0/3
      192.168.255.0/24 is variably subnetted, 2 subnets, 2 masks
C        192.168.255.0/24 is directly connected, GigabitEthernet0/0
L        192.168.255.7/32 is directly connected, GigabitEthernet0/0
```

### 3.4 `show ip dhcp binding`
Each pool has an active lease on its own subnet. Because the .1 gateway addresses are excluded, both clients received .2.
```
R1#show ip dhcp binding
IP address       Client-ID/              Lease expiration        Type
                 Hardware address/
                 User name
192.168.10.2     0152.5400.7fe0.7e       Nov 22 2026 10:21 PM    Automatic
192.168.11.2     0152.5400.37e9.02       Nov 22 2026 10:21 PM    Automatic
```

### 3.5 `show hosts`
```
R1#show hosts
Default domain is not set
Name/address lookup uses domain service
Name servers are 192.168.255.1

Host                      Port  Flags      Age Type   Address(es)
server.headington.edu     None  (perm, OK)  0   IP    192.168.20.100
```

## 4. Server Verification (DH-Server)
```
DH-Server:~$ ip addr show eth0
2: eth0: <BROADCAST,MULTICAST,UP,LOWER_UP> mtu 1500 qdisc pfifo_fast state UP qlen 1000
    link/ether 52:54:00:e1:e7:41 brd ff:ff:ff:ff:ff:ff
    inet 192.168.20.100/24 scope global eth0
       valid_lft forever preferred_lft forever
    inet6 fe80::5054:ff:fee1:e741/64 scope link
       valid_lft forever preferred_lft forever
DH-Server:~$ ip route
default via 192.168.20.1 dev eth0
192.168.20.0/24 dev eth0 scope link  src 192.168.20.100
```
The server has the static IP 192.168.20.100/24 and a default route through R1's Gi0/3 (192.168.20.1), so it can send replies back to clients on the other subnets.

## 5. Client Verification
### 5.1 DH-Client1 (192.168.10.2)
```
DH-Client1:~$ ping -c 4 192.168.20.100
PING 192.168.20.100 (192.168.20.100): 56 data bytes
64 bytes from 192.168.20.100: seq=0 ttl=42 time=20.019 ms
64 bytes from 192.168.20.100: seq=1 ttl=42 time=6.547 ms
64 bytes from 192.168.20.100: seq=2 ttl=42 time=2.951 ms
64 bytes from 192.168.20.100: seq=3 ttl=42 time=5.670 ms

--- 192.168.20.100 ping statistics ---
4 packets transmitted, 4 packets received, 0% packet loss
round-trip min/avg/max = 2.951/8.796/20.019 ms

DH-Client1:~$ nslookup -type=A server.headington.edu
Server:         192.168.10.1
Address:        192.168.10.1:53

Non-authoritative answer:
Name:   server.headington.edu
Address: 192.168.20.100
```

### 5.2 DH-Client2 (192.168.11.2)
```
DH-Client2:~$ ping -c 4 192.168.20.100
PING 192.168.20.100 (192.168.20.100): 56 data bytes
64 bytes from 192.168.20.100: seq=0 ttl=42 time=4.652 ms
64 bytes from 192.168.20.100: seq=1 ttl=42 time=4.062 ms
64 bytes from 192.168.20.100: seq=2 ttl=42 time=4.321 ms
64 bytes from 192.168.20.100: seq=3 ttl=42 time=4.125 ms

--- 192.168.20.100 ping statistics ---
4 packets transmitted, 4 packets received, 0% packet loss
round-trip min/avg/max = 4.062/4.290/4.652 ms

DH-Client2:~$ nslookup -type=A server.headington.edu
Server:         192.168.11.1
Address:        192.168.11.1:53

Non-authoritative answer:
Name:   server.headington.edu
Address: 192.168.20.100
```

## 6. Wireshark DNS Capture (`sprint_4_dns_lookup.pcap`)
Captured on the DH-Client1 ↔ DH-R1 (Gi0/1) link while running `nslookup -type=A server.headington.edu`. Display filter: `dns`.

![DNS capture](images/dns_capture.png)

| Frame | Time (UTC) | Direction | Packet | Annotation |
|---|---|---|---|---|
| 16 | 2026-11-21 22:31:13 | 192.168.10.2 → 192.168.10.1 | UDP 54299 → **53** | **DNS Standard Query** (Flags 0x0120, recursion desired), Transaction ID **0x3095**, Type **A**, Name `server.headington.edu` |
| 17 | 2026-11-21 22:31:13 | 192.168.10.1 → 192.168.10.2 | UDP **53** → 54299 | **DNS Standard Query Response** (Flags 0x8180, No error), Transaction ID **0x3095** (matches the query), 1 Answer RR: `server.headington.edu A` **192.168.20.100** |

Frames 3–10 of the same capture are the four ICMP Echo Request/Reply pairs between DH-Client1 (192.168.10.2) and DH-Server (192.168.20.100). They show cross-subnet connectivity through R1.

## 7. Summary
- R1 routes between three directly connected subnets (Connected routes, so no static routes are needed), and all interfaces are up/up.
- CLIENT1_POOL and CLIENT2_POOL leased 192.168.10.2 and 192.168.11.2 to the clients, along with their gateway (option 3) and DNS server (option 6). The .1 gateway addresses are excluded.
- R1 resolves `server.headington.edu` → 192.168.20.100 from its static host table and forwards external names to 192.168.255.1.
- Both clients resolve the name and reach the game server across subnets with 0% packet loss.
- NAT overload on Gi0/0 (192.168.255.7) lets every subnet reach the internet through the External Connector.
