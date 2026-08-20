#!/bin/bash

nohup python -u ./coding_test/test2.py --title 'Report' --body Content1 Content2 Content3 --footer 'Ending' --output './coding_test/out2.txt' > ./coding_test/out3.log &
