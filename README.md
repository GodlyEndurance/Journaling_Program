# Installation

Pre-requisites: 
1. Download docker.
2. Download this repository


## Instructions:

### For Running Database
1. Go to the Database folder inside the backend folder (related commands: cd, ls)
2. Run in the terminal of this IDE: ```docker compose up -d --build```

  -d makes the database run in the background, giving back your terminal to do stuff with it.
  --build rebuilds the docker container(s) again (from the docker yml file). It will redownload every package inside that file again.


