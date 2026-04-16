"""
main.py
----------
Entry point of the code. Enter cli form here:
    
    python main.py user create alice alice@example.com
    python main.py project create 1 "My Project"
    python main.py task add 1 "Write tests" --priority 3
    python main.py backup now
    python main.py sync
"""
    
from cli_main import main

if __name__ == "__main__":
    main()
    
