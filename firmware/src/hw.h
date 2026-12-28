#pragma once
#include <stdint.h>
void usb_init(void);
void usb_poll(void);
void usb_send(uint32_t packet);
