# System
## Hardware
- OrangePi 5, 4GB
- Alfa AWUS036ACM Wi-Fi adapter
- RTL-SDR v4 
- Holyiot nRF52840 (Bluetooth/ BLE)

## OS
Armbian Minimal (Debian)

## Set Armbian
1. Use Armbian imager to flash the SD card
2. Boot the system and follow the prompts
3. Rename the system by gining the command ```armbian-config``` and navigate to Localisation > Change System Hostname. Change the name to "RF-Watcher"
4. We can now run the OrangePi Headless

# Installation
- From a diffrent system use a SSH client (e.g. PUTTY) to ppen a new connection to RF-Watcher.
- Update the OS by running apt ```sudo apt update``` and ```sudo apt upgrade```
- Install Kismet following the instructions on https://www.kismetwireless.net/packages/ with the suid-root helper. Don't forget to continue the steps under https://www.kismetwireless.net/packages/#suid-root--privileged-capture
- Create a kismet_site.conf file: ```sudo nano /etc/kismet/kismet_site.conf``` and add the following site config for now: 
```
server_name=RF-Watcher
server_description=The RF home security camera
```
- Start kistmet by typing ```kismet```, navigate to http://rf-watcher:2501/ and follow the setup
- Signin and configure your sources

# Data sources
## Alfa AWUS036ACM Wi-Fi adapter
this one is plug and play, just plug it in and it should be recconized in Kismet

## RTL-SDR v4 
- Install the rtl-433 package ```sudo apt install rtl-433```
- Now it is plug and play, but it does show two rtl-433 devices now

## Holyiot nRF52840 
Holyiot nRF52840 is a nice device, but not the easyest approach. You might considder using a diffrent device for Bluetooth. 

### nRF52840 BLE Sniffer Firmware

The Holyiot nRF52840 dongle needs to be flashed with Zephyr HCI USB firmware to function as a standard Bluetooth HCI adapter for Kismet.

A pre-built firmware is included in `firmware/zephyr.hex`. Flash it using the nRF Connect for Desktop Programmer following the [Holyiot manual](https://manuals.plus/holyiot/nrf52840-usb-dongle-with-power-amplification-manual).

After flashing, the dongle registers as a standard Bluetooth HCI device. On first use you may need to:

```bash
sudo modprobe btusb
echo "2fe3 000c" | sudo tee /sys/bus/usb/drivers/btusb/new_id
hciconfig  # should show hci0 UP RUNNING
```

To make this persistent across reboots:

```bash
echo "btusb" | sudo tee -a /etc/modules-load.d/btusb.conf
echo 'ACTION=="add", SUBSYSTEM=="usb", ATTR{idVendor}=="2fe3", ATTR{idProduct}=="000c", RUN+="/bin/sh -c '\''echo 2fe3 000c > /sys/bus/usb/drivers/btusb/new_id'\''"' | sudo tee /etc/udev/rules.d/99-nrf52840-hci.rules
sudo udevadm control --reload-rules
```

#### Building firmware from source (optional)

If you want to build the firmware yourself instead of using the pre-built hex:

```bash
sudo apt install git cmake ninja-build gperf ccache dfu-util \
  device-tree-compiler python3-venv -y

python3 -m venv ~/zephyr-venv
source ~/zephyr-venv/bin/activate
pip install west

west init ~/zephyrproject
cd ~/zephyrproject && west update
pip install -r zephyr/scripts/requirements.txt

# Install Zephyr SDK (use x86_64 instead of aarch64 if building on x86)
cd ~
wget https://github.com/zephyrproject-rtos/sdk-ng/releases/download/v1.0.1/zephyr-sdk-1.0.1_linux-aarch64_minimal.tar.xz
tar xf zephyr-sdk-1.0.1_linux-aarch64_minimal.tar.xz
cd zephyr-sdk-1.0.1
./setup.sh -t arm-zephyr-eabi

# Build
cd ~/zephyrproject/zephyr
west build -p always -b nrf52840dongle/nrf52840 samples/bluetooth/hci_usb
```

-The output hex is at `~/zephyrproject/zephyr/build/zephyr/zephyr.hex`. Flash it via nRF Connect for Desktop Programmer on a machine with USB access to the dongle.

- Update the kismet_site.conf, first het the wifi device name ```ip link show```. Likely the 'wlx..' one. 
- ```sudo nano /etc/kismet/kismet_site.conf``` and add
```
source=<<REPLACE wlx...>>:type=linuxwifi,name=wifi24
source=hci0:type=linuxbluetooth,name=ble
source=rtl433-0:type=rtl433,name=subghz
```

# Run as service on boot
We what to run Kismet after every reboot: 
```
sudo systemctl enable kismet
sudo systemctl edit kismet

Add the following after the first comment block:
```
[Service]
[Service]
User=<<user>>
Group=<<user>>

Environment=HOME=/home/<<user>>
Environment=XDG_RUNTIME_DIR=/run/user/1000
WorkingDirectory=/home/<<user>>
```

sudo systemctl daemon-reexec
sudo systemctl daemon-reload
sudo systemctl start kismet
sudo systemctl status kismet

```
