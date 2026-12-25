/* The fake IMU chip: a small register map in the style of an MPU-6050.
 * It has no idea which bus is talking to it. */
#include "FreeRTOS.h"
#include "task.h"
#include "sim_internal.h"

#define PWR_SLEEP    0x40u

static uint8_t ucPwrMgmt1 = PWR_SLEEP;      /* like the real chip: asleep at power-on */

uint8_t IMU_ReadReg( uint8_t ucReg )
{
    if( ucReg == IMU_REG_WHO_AM_I )
    {
        return 0x68;
    }

    if( ucReg == IMU_REG_PWR_MGMT_1 )
    {
        return ucPwrMgmt1;
    }

    if( ( ucReg < IMU_REG_ACCEL_X_H ) || ( ucReg >= IMU_REG_GYRO_X_H + 6u ) || ( ucPwrMgmt1 & PWR_SLEEP ) )
    {
        return 0;                           /* asleep, or a register we don't model */
    }

    /* accel X, Y, Z, temperature, gyro X, Y, Z */
    int16_t sWords[ 7 ] = { 0, 0, 16384, 0, 0, -50, 25 };   /* accel Z = 1 g */

    /* Gyro X climbs 0, 1, ... 99 and starts again, one step every 10 ms. */
    sWords[ 4 ] = ( int16_t ) ( ( xTaskGetTickCountFromISR() / 10u ) % 100u );

    uint32_t ulOffset = ucReg - IMU_REG_ACCEL_X_H;
    uint16_t usWord = ( uint16_t ) sWords[ ulOffset / 2u ];

    return ( ulOffset & 1u ) ? ( uint8_t ) usWord : ( uint8_t ) ( usWord >> 8 );
}

void IMU_WriteReg( uint8_t ucReg, uint8_t ucValue )
{
    if( ucReg == IMU_REG_PWR_MGMT_1 )
    {
        ucPwrMgmt1 = ucValue;
    }
}
