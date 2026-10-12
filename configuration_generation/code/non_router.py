class NonRouter:
    def __init__(self, hostname:str, linked_router:str, AS_number:int, image:str, second_ip=None):
        self.hostname = hostname
        self.linked_router = linked_router
        self.AS_number = AS_number
        self.link_interface = "eth1"
        self.image = image
        self.second_ip = second_ip

    def generate_commands(self, routers:dict[str, "Router"]) -> list[str]:
        commands = []
        target_router = routers[self.linked_router]
        subnetwork = routers[self.linked_router].subnetworks_per_link[self.hostname]
        self.personal_ip = subnetwork.get_ip_address_with_router_id(subnetwork.get_next_router_id())
        commands.append(f"                - ip -6 addr add {str(self.personal_ip)}/{subnetwork.start_of_free_spots * 16} dev {self.link_interface}")
        if self.second_ip is not None:
            commands.append(f"                - ip -6 addr add {self.second_ip} dev {self.link_interface}")
        commands.append(f"                - ip -6 route replace default via {str(target_router.ip_per_link[self.hostname])} dev {self.link_interface}")
        self.finished_commands = "\n".join(commands)



