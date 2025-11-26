import pyvisa

def find_usb_instruments():
    """Find and list all SCPI instruments without disrupting connections."""
    
    # Create a resource manager
    rm = pyvisa.ResourceManager()
    
    # Get list of all resources
    resources = rm.list_resources()
    
    print(f"Found {len(resources)} resource(s):\n")
    
    if not resources:
        print("No devices found.")
        return
    
    for i, resource in enumerate(resources, 1):
        print(f"{i}. {resource}")
        
        # Try to get resource info without opening
        try:
            info = rm.resource_info(resource)
            print(f"   Interface: {info.interface_type.name}")
            if hasattr(info, 'interface_board_number'):
                print(f"   Board: {info.interface_board_number}")
        except:
            pass
        
        print()
    
    print("\nTo query a specific device, run:")
    print("  rm = pyvisa.ResourceManager()")
    print("  inst = rm.open_resource('RESOURCE_NAME_HERE')")
    print("  print(inst.query('*IDN?'))")
    print("  inst.close()")
    
    rm.close()

if __name__ == "__main__":
    find_usb_instruments()