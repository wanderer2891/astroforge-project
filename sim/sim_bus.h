/* Simulated I2C and SPI hardware for the QEMU practice project.
 *
 * QEMU gives us a CPU, a timer and a serial port, but no IMU. These files play
 * the part of the missing hardware:
 *
 *   your driver  ->  bus peripheral (sim_i2c.c / sim_spi.c)  ->  IMU chip (sim_imu.c)
 *
 * The functions below stand in for the peripheral's registers. On a real MCU
 * you would write "START" into a control register; here you call I2C_Start().
 * Every call returns at once, and the bus stays BUSY for as long as the real
 * wires would need (400 kHz for I2C, 10 MHz for SPI). */
#ifndef SIM_BUS_H
#define SIM_BUS_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* ---- Time ------------------------------------------------------------- */
void     SIM_Init( void );          /* call once, before the scheduler starts */
uint32_t SIM_Micros( void );        /* microseconds; wraps after 171 s */
uint32_t SIM_ElapsedUs( uint32_t ulStart );   /* time since a SIM_Micros() value */

/* ---- I2C peripheral (400 kHz) ----------------------------------------- */
#define I2C_BUSY    ( 1u << 0 )     /* something is still moving on the wires */
#define I2C_NACK    ( 1u << 1 )     /* the last byte we sent was not ACKed */

#define I2C_WRITE   0u              /* R/W bit: 0 = the MCU writes */
#define I2C_READ    1u              /*          1 = the MCU reads  */

void     I2C_Start( void );                 /* S, or Sr if a transfer is open */
void     I2C_SendByte( uint8_t ucByte );    /* 8 bits out, then the chip's ACK/NACK */
void     I2C_RequestByte( bool bAck );      /* 8 bits in, then OUR ACK or NACK */
uint8_t  I2C_GetByte( void );               /* the byte that came in */
void     I2C_Stop( void );                  /* P */
void     I2C_PulseClock( void );            /* one SCL pulse, to free a stuck bus */
uint32_t I2C_Status( void );                /* I2C_BUSY | I2C_NACK */

/* ---- SPI peripheral (10 MHz) ------------------------------------------ */
#define SPI_BUSY    ( 1u << 0 )     /* bytes are still moving */

void     SPI_SetMode( uint32_t ulMode );    /* 0 to 3; the IMU accepts 0 and 3 */
void     SPI_Select( void );                /* CS low  */
void     SPI_Deselect( void );              /* CS high */
void     SPI_SendByte( uint8_t ucByte );    /* 8 bits out AND 8 bits in */
uint8_t  SPI_GetByte( void );               /* the byte that came in */
uint32_t SPI_Status( void );

/* DMA: the hardware moves all the bytes, then raises ONE interrupt.
 * Do not touch pucRx before that interrupt. */
void     SPI_StartDma( const uint8_t * pucTx, uint8_t * pucRx, size_t xLen );
void     SPI_DMA_IRQHandler( void );        /* write your own; the default does nothing */

/* ---- What a logic analyzer would show --------------------------------- */
void     SIM_TraceClear( void );
void     SIM_TracePrint( void );    /* S | 0x68+W | A | 0x75 | A | Sr | ... */

/* ---- Breaking things on purpose --------------------------------------- */
typedef enum
{
    SIM_FAULT_NONE,
    SIM_FAULT_UNPLUGGED,    /* the IMU is dead or its connector is out */
    SIM_FAULT_SDA_STUCK     /* the IMU holds SDA low: the I2C bus never finishes */
} SimFault_t;

void     SIM_SetFault( SimFault_t eFault );

/* ---- The fake IMU chip (register map in the style of an MPU-6050) ------ */
#define IMU_I2C_ADDR        0x68u
#define IMU_REG_ACCEL_X_H   0x3Bu   /* accel X, Y, Z: 2 bytes each, high byte first */
#define IMU_REG_GYRO_X_H    0x43u   /* gyro  X, Y, Z: 2 bytes each, high byte first */
#define IMU_REG_PWR_MGMT_1  0x6Bu   /* reset value 0x40 = asleep; write 0 to wake */
#define IMU_REG_WHO_AM_I    0x75u   /* always reads 0x68 */
#define IMU_SPI_READ        0x80u   /* SPI: set this bit in the register byte to read */
#define IMU_SPI_WRITE       0x00u   /* SPI: set this bit in the register byte to write */
#endif
