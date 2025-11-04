source /cvmfs/sft.cern.ch/lcg/views/LCG_102/x86_64-centos9-gcc11-opt/setup.sh

python3 -m venv /eos/user/${USER::1}/$USER/autoQuanTrade/
source /eos/user/${USER::1}/$USER/autoQuanTrade/bin/activate

export PYTHONPATH="/eos/user/${USER::1}/$USER/autoQuanTrade/lib/python3.9/site-packages/:$PYTHONPATH"

pip install python-okx
