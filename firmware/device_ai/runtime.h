#pragma once
#include <driver/i2c_master.h>
void device_init(i2c_master_bus_handle_t bus);
void device_start();
void device_emotion(const char* emotion);
