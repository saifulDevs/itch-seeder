import os
import re
import yaml

def load_mongo_config():
    # Default fallback values
    config = {
        "user": "admin",
        "pass": "admin123",
        "host": "localhost",
        "port": 27017,
        "db": "trading"
    }
    
    # Try to read from local seeder config, fallback to main project config
    seeder_dir = os.path.dirname(os.path.abspath(__file__))
    local_config_path = os.path.join(seeder_dir, "config.yml")
    itch_config_path = os.path.join(seeder_dir, "..", "itch", "config.yml")
    
    config_path = local_config_path if os.path.exists(local_config_path) else itch_config_path
    
    if os.path.exists(config_path):
        try:
            with open(config_path, "r") as f:
                content = f.read()
                
            # Parse using PyYAML
            try:
                data = yaml.safe_load(content)
                if "mongo" in data:
                    config.update(data["mongo"])
                    print(f"[Config] Successfully parsed config from {config_path} using PyYAML.")
                    return config
            except Exception:
                pass
                
            # Regex fallback in case of PyYAML issues
            print("[Config] YAML parser failed. Using regex fallback to extract MongoDB credentials...")
            mongo_section = re.search(r"mongo:\s*\n((?:\s+.*\n?)+)", content)
            if mongo_section:
                lines = mongo_section.group(1).split("\n")
                for line in lines:
                    match = re.match(r"\s*(\w+):\s*(.*)", line)
                    if match:
                        key, val = match.groups()
                        # Clean quotes and strip whitespace
                        val = val.strip().strip("'\"")
                        if val.isdigit():
                            val = int(val)
                        config[key] = val
                print(f"[Config] Successfully parsed MongoDB credentials via Regex from {itch_config_path}.")
        except Exception as e:
            print(f"[Config] Error reading {itch_config_path}: {e}. Using defaults.")
            
    return config

MONGO_CONFIG = load_mongo_config()
