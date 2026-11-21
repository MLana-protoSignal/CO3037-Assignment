# Main-Node nha kinh

Project moi, chia file giong Sub_node. Gateway dung USB Serial 115200 baud.
Khong can ket noi vao AP cua Sub. Main dung WIFI_STA va ESP-NOW kenh 1.

## File
- src/main.cpp: setup, tao task, LED.
- src/global.cpp va include/global.h: MAC Sub va cau hinh chu ky.
- src/espnow.cpp va src/espnow.h: giao thuc dung chung Sub, queue lenh/RX,
  gui tung lenh va cho phan hoi.
- src/temp_humi_monitor.cpp va include/temp_humi_monitor.h: doc DHT20 I2C.
- src/gateway.cpp va include/gateway.h: nhan lenh Serial, in JSON tung dong.
- lib/DHT20: thu vien goc sao chep tu project Node hien co.
- boards/yolo_uno.json: cau hinh board giong project hien co.

## Cai dat
1. Mo thu muc Main_node trong VS Code PlatformIO.
2. Sua subMacs trong src/global.cpp bang MAC STA thuc te in tren Serial Sub.
   Moi dong la mot Sub, ID bat dau tu 1. MAC toan 0 la chua cau hinh, khong gui.
   Khong dung BSSID/MAC AP thay MAC STA. Khong tu quet AP trong ban nay.
3. DHT20: SDA GPIO11, SCL GPIO12, GND chung, nguon theo module.
4. Build: pio run -e yolo_uno. Upload den dung cong COM cua Main.
5. Gateway/Serial Monitor: 115200 baud, ket thuc moi lenh bang newline LF.
   Chi mot chuong trinh duoc mo cong COM tai mot thoi diem.

## Lenh Gateway -> Main
GET         : lay DHT20 va gui yeu cau den tat ca Sub da cau hinh
GET 1       : hoi do am va trang thai relay Sub 1
ON 1        : yeu cau bat bom Sub 1
OFF 1       : yeu cau tat bom Sub 1
DHT         : yeu cau doc nhiet do/do am khong khi
Thay 1 bang ID node can dieu khien. Lenh phan biet chu hoa/thuong.
DHT giu khoang cach toi thieu giua cac lan doc theo thu vien.

## Main -> Gateway
Du lieu JSON tung dong; Gateway parse JSON va bo qua log he thong neu co.
{"type":"climate","temperature":28.50,"humidity":65.00,"valid":true}
{"type":"soil","node_id":1,"mac":"AA:BB:CC:11:22:33","command":2,"soil_moisture":45.00,"sensor_ok":true,"pump_state":true}
{"type":"event","event":"reply_timeout","node_id":1,"command":3}

Main tu hoi Sub moi 10 giay, DHT moi 2 giay (global.h).
Gui mot lenh tai mot thoi diem, cho phan hoi ung dung toi da 1500 ms.
Command: 1 lay du lieu, 2 bat relay, 3 tat relay; y het Sub_node.
Chi phan hoi tu MAC da khai bao va co command trung lenh dang cho moi duoc nhan.
Phan hoi soil sau ON/OFF la xac nhan trang thai GPIO relay, khong phai do may bom.
Gateway so sanh pump_state de nhan biet thay doi va thong bao ngay.
reply_timeout chi noi khong nhan duoc phan hoi; khong chung minh bom da tat/bat.
Khong tu gui lai ON/OFF. Giao thuc Sub chua co request ID, nen phan hoi tre
cung MAC/cung command co the bi nham voi lenh moi; doi giao thuc can doi ca hai ben.
Queue lenh gioi han 16, neu day Main phat command_queue_full.
Node chua cau hinh MAC bao mac_not_configured luc khoi dong.
So do sao: moi Sub chi tra loi Main; Main phan biet Sub bang MAC.

## Pham vi
Main khong chay AI, khong ket noi CoreIoT/ThingsBoard, khong luu DB hay gui email.
Gateway tren PC nhan JSON, luu du lieu, chay AI, gui ON/OFF, dong bo server va
RuleChain thong bao. Ban nay chon USB thay cho WiFi Gateway theo de bai.
Khong co nut bam theo yeu cau moi; chua co reset toan he thong tu xa.
LED48 nhay bao task LED chay; NeoPixel45 do = DHT loi/chua do hoac ESP-NOW init loi,
xanh la 1 giay khi nhan phan hoi hop le, xanh duong = san sang cho.
Den khong xac nhan tat ca Sub dang online. Dung reply_timeout tren Gateway.
Thu vien DHT20 goc dung read() cho ket qua, co the cho lau neu cam bien loi;
task ESP-NOW tach rieng nen khong phu thuoc vao task doc DHT.

## Kiem tra phan cung (chua thuc hien)
1. Nho thay MAC, nap dung Main va Sub; kiem tra cung kenh 1.
2. GET 1: phai nhan soil cua dung MAC, do am khop LCD Sub.
3. ON 1 / OFF 1: kiem tra relay LOW/HIGH va pump_state true/false.
4. Voi hai Sub, dieu khien tung node, node con lai khong doi trang thai.
5. Tat nguon Sub: doi reply_timeout, cam lai va GET de kiem tra phuc hoi.
6. Rut DHT: valid=false/dht_error neu lan doc tra loi loi, ESP-NOW van xu ly rieng.
7. Thu lenh sai/ID sai va nhieu lenh: invalid_command/invalid_node/command_queue_full.
8. Gateway gui ON/OFF va doi phan hoi soil truoc khi ket luan lenh thanh cong.
