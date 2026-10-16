from autonomous_system import AS

LINKS_STANDARD = ["eth1", "eth2", "eth3", "eth4", "eth5", "eth6", "eth7", "eth8"]
NOM_PROCESSUS_IGP_PAR_DEFAUT = "1984"
IPV6_UNICAST_STRING = """no ip domain lookup
ipv6 unicast-routing
ipv6 cef
"""
LOCAL_PREF_ROUTE_MAPS = """
route-map tag_pref_provider permit 10
 set local-preference 100
route-map tag_pref_peer permit 10
 set local-preference 200
route-map tag_pref_customer permit 10
 set local-preference 300
"""
STANDARD_LOOPBACK_INTERFACE = "lo"

FRR_IMAGE = "quay.io/frrouting/frr:10.7.1"

def get_ospf_config_string(AS, router):
    """
    Fonction qui génère la configuration OSPF d'un routeur avec son AS

    entrées : AS: Autonomous System et router un Router
    sortie : str contenant la configuration correspondante
    """
    ospf_config_string = f"router ospf6\n"
    ospf_config_string += f" ospf6 router-id {router.router_id}.{router.router_id}.{router.router_id}.{router.router_id}\n"# network {router.loopback_address}/128 area 0\n"
    #for passive in router.passive_interfaces:
    #    ospf_config_string += f" passive-interface {passive}\n"
    return ospf_config_string


def get_rip_config_string(AS, router):
    """
    Fonction qui génère la configuration RIP d'un routeur avec son AS

    entrées : AS: Autonomous System et router un Router
    sortie : str contenant la configuration correspondante
    """
    rip_config_string = f"ipv6 router rip {NOM_PROCESSUS_IGP_PAR_DEFAUT}\n"
    for passive in router.passive_interfaces:
        pass
        #rip_config_string += f" passive-interface {passive}\n"
    return rip_config_string


def get_final_config_string(AS: AS, router: "Router", mode: str):
	"""
	Génère le string de configuration "final" pour un router, à mettre à la place de sa configuration interne

	entrées : AS: Autonomous System et router un Router, ainsi que mode indiquant si on est en "cfg" ou "telnet"
	sortie : str contenant la configuration correspondante (bien complète, pas besoin de parsing ou de manipulation de string en +) OU liste de str de commandes si mode == "telnet"
	"""
	if mode == "telnet":
		# todo : telnet command
		return get_all_telnet_commands(AS, router)
	if AS.internal_routing == "OSPF":
		internal_routing = get_ospf_config_string(AS, router)
	else:
		internal_routing = get_rip_config_string(AS, router)
	total_interface_string = ""
	for config_string in router.config_str_per_link.values():
		total_interface_string += config_string
	route_maps = ""
	community_lists = AS.full_community_lists
	for autonomous in router.used_route_maps:
		route_maps += AS.community_data[autonomous]["route_map_in"]
	route_maps += AS.global_route_map_out
	return f"""!
!
!
!
!
!
service timestamps debug datetime msec
service timestamps log datetime msec
no service password-encryption
!
hostname {router.hostname}
!
boot-start-marker
boot-end-marker
!
!
!
no aaa new-model
no ip icmp rate-limit unreachable
ip cef
!
!
!
!
!
!
no ip domain lookup
ipv6 unicast-routing
ipv6 cef
!
!
multilink bundle-name authenticated
!
!
!
!
{router.static_routes}
!
!
!
!
ip tcp synwait-time 5
no cdp log mismatch duplex
! 
!
!
ip bgp-community new-format
!
!
!
!
!
!
!
!
!
interface {STANDARD_LOOPBACK_INTERFACE}
 no ip address
 negotiation auto
 ipv6 enable
 ipv6 address {router.loopback_address}/128
 {router.internal_routing_loopback_config}
!
!
{total_interface_string}
{router.config_bgp}
!
ip forward-protocol nd
!
!
no ip http server
no ip http secure-server
!
!
{internal_routing}
!
{community_lists}
!
{route_maps}
!
!
control-plane
!
!
line con 0
 exec-timeout 0 0
 privilege level 15
 logging synchronous
 stopbits 1
line aux 0
 exec-timeout 0 0
 privilege level 15
 logging synchronous
 stopbits 1
line vty 0 4
 login
!
!
end
"""


def get_all_telnet_commands(AS:AS, router:"Router"):
	"""
	Génère et renvoie une liste de commandes telnet à partir d'un AS et d'un routeur que l'on SUPPOSE avoir été configuré en mode "telnet"
	
	entrées : AS: Autonomous System et router un Router
	sortie : liste de str de commandes telnet à exécuter telles quelles sur une session telnet ouverte du routeur correspondant dans le projet GNS3 voulu
	"""
	community_list_setup = AS.full_community_lists.split("\n")
	liste_raw = AS.global_route_map_out.split("\n")
	if len(liste_raw) > 3:
		route_maps_setup = liste_raw[:len(liste_raw) - 3] + ["exit"] + [liste_raw[-3]] + ["exit"]
	else:
		route_maps_setup = [AS.global_route_map_out.split("\n")[0]] + ["exit"]
	if AS.internal_routing == "OSPF":
		internal_routing = get_ospf_config_string(AS, router).split("\n") + ["exit"]
	else:
		internal_routing = get_rip_config_string(AS, router).split("\n") + ["exit"]
	bgp_setup = router.config_bgp.split("\n")
	loopback_setup = router.internal_routing_loopback_config.split("\n") + ["exit"]
	for autonomous in router.used_route_maps:
		route_maps_setup += AS.community_data[autonomous]["route_map_in"].split("\n")
		route_maps_setup += ["exit"]
		
	interface_configs = []
	for interface in router.config_str_per_link.values():
		interface_configs += interface.split("\n")
	final = (["config t", "ip bgp-community new-format",
	          "ipv6 unicast-routing"] + community_list_setup + route_maps_setup + internal_routing + loopback_setup + interface_configs + bgp_setup)
	for commande in list(final):
		if "!" in commande:
			final.remove(commande)
		elif commande == "":
			final.remove(commande)
	return final

def generate_clab_conf(routers:dict[str, "Router"], non_routers:dict[str, "NonRouter"], lab_name:str = "default-cdn-lab") -> str:
	nodes = []
	endpoints = []
	links = set()
	for router in routers.values():
		nodes.append(f"""
        {router.hostname}:
            kind: linux
            image: {FRR_IMAGE}
            binds:
                - routers/{router.hostname}/daemons:/etc/frr/daemons
                - routers/{router.hostname}/frr.conf:/etc/frr/frr.conf
            sysctls:
                net.ipv6.conf.all.forwarding: 1
                net.ipv6.conf.default.forwarding: 1
""")
		for (link, interface) in router.interface_per_link.items():
			if (link, router.hostname) not in links:
				links.add((router.hostname, link))
				if router.type_per_link_hostname[link] == "Router":
					endpoints.append(f"""
        - endpoints: ["{router.hostname}:{interface}", "{link}:{routers[link].interface_per_link[router.hostname]}"]""")
				else:
					endpoints.append(f"""
        - endpoints: ["{router.hostname}:{interface}", "{link}:{non_routers[link].link_interface}"]""")
	for non_router in non_routers.values():
		
		nodes.append(f"""
        {non_router.hostname}:
            kind: linux
            image: {non_router.image}
            sysctls:
                net.ipv6.conf.all.forwarding: 1
                net.ipv6.conf.default.forwarding: 1
            exec:
{non_router.finished_commands}
""")

	nodes_str = "".join(nodes)
	endpoints_str = "".join(endpoints)
	return f"""
name: {lab_name}

topology:
    nodes:
        {nodes_str}
  
    links:
        {endpoints_str}
"""

def generate_daemons_conf() -> str:
	return """
# This file tells the frr package which daemons to start.
#
# Sample configurations for these daemons can be found in
# /usr/share/doc/frr/examples/.
#
# ATTENTION:
#
# When activating a daemon for the first time, a config file, even if it is
# empty, has to be present *and* be owned by the user and group "frr", else
# the daemon will not be started by /etc/init.d/frr. The permissions should
# be u=rw,g=r,o=.
# When using "vtysh" such a config file is also needed. It should be owned by
# group "frrvty" and set to ug=rw,o= though. Check /etc/pam.d/frr, too.
#
# The watchfrr, zebra and staticd daemons are always started.
#
bgpd=yes
ospfd=yes
ospf6d=yes
ripd=no
ripngd=no
isisd=no
pimd=no
ldpd=no
nhrpd=no
eigrpd=no
babeld=no
sharpd=no
pbrd=no
bfdd=no
fabricd=no
vrrpd=no

#
# If this option is set the /etc/init.d/frr script automatically loads
# the config via "vtysh -b" when the servers are started.
# Check /etc/pam.d/frr if you intend to use "vtysh"!
#
vtysh_enable=yes
zebra_options="  -A 127.0.0.1 -s 90000000"
bgpd_options="   -A 127.0.0.1"
ospfd_options="  -A 127.0.0.1"
ospf6d_options=" -A ::1"
ripd_options="   -A 127.0.0.1"
ripngd_options=" -A ::1"
isisd_options="  -A 127.0.0.1"
pimd_options="   -A 127.0.0.1"
ldpd_options="   -A 127.0.0.1"
nhrpd_options="  -A 127.0.0.1"
eigrpd_options=" -A 127.0.0.1"
babeld_options=" -A 127.0.0.1"
sharpd_options=" -A 127.0.0.1"
pbrd_options="   -A 127.0.0.1"
staticd_options="-A 127.0.0.1"
bfdd_options="   -A 127.0.0.1"
fabricd_options="-A 127.0.0.1"
vrrpd_options="  -A 127.0.0.1"

# configuration profile
#
#frr_profile="traditional"
#frr_profile="datacenter"

#
# This is the maximum number of FD's that will be available.
# Upon startup this is read by the control files and ulimit
# is called.  Uncomment and use a reasonable value for your
# setup if you are expecting a large number of peers in
# say BGP.
#MAX_FDS=1024

# The list of daemons to watch is automatically generated by the init script.
#watchfrr_options=""

# To make watchfrr create/join the specified netns, use the following option:
#watchfrr_options="--netns"
# This only has an effect in /etc/frr/<somename>/daemons, and you need to
# start FRR with "/usr/lib/frr/frrinit.sh start <somename>".

# for debugging purposes, you can specify a "wrap" command to start instead
# of starting the daemon directly, e.g. to use valgrind on ospfd:
#   ospfd_wrap="/usr/bin/valgrind"
# or you can use "all_wrap" for all daemons, e.g. to use perf record:
#   all_wrap="/usr/bin/perf record --call-graph -"
# the normal daemon command is added to this at the end.
"""