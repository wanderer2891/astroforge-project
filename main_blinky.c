/* Step 1: talk to the IMU over I2C.
 *
 * imu_read_reg() is finished and works. It reads ONE register.
 * Your job is imu_read_regs(), further down, which reads SEVERAL in a row. */
#include <stdio.h>
#include "FreeRTOS.h"
#include "task.h"
#include "sim_bus.h"

#define I2C_TIMEOUT_US    1000

/*////////////////////////////////////////////////////////////////////////////*/
/*////////////////////////////////////////////////////////////////////////////*/
typedef enum
{
    IMU_OK,
    IMU_ERR_NACK,       /* nobody answered: dead or unplugged */
    IMU_ERR_TIMEOUT,    /* the bus never finished: stuck */
    IMU_ERR_TODO        /* not written yet */
} ImuStatus_t;

/* Wait for the current bus action to end, but never for ever. */
/*////////////////////////////////////////////////////////////////////////////*/
/*////////////////////////////////////////////////////////////////////////////*/
static ImuStatus_t i2c_wait( void )
{
    uint32_t ulStart = SIM_Micros();

    while( I2C_Status() & I2C_BUSY )
    {
        if( SIM_ElapsedUs( ulStart ) > I2C_TIMEOUT_US )
        {
            return IMU_ERR_TIMEOUT;
        }
    }

    return ( I2C_Status() & I2C_NACK ) ? IMU_ERR_NACK : IMU_OK;
}

/* S | 0x68+W | A | reg | A | Sr | 0x68+R | A | [data] | N | P */
/*////////////////////////////////////////////////////////////////////////////*/
/*////////////////////////////////////////////////////////////////////////////*/
static ImuStatus_t imu_read_reg( uint8_t ucReg, uint8_t * pucValue )
{
    ImuStatus_t eStatus;

    I2C_Start();                                                /* S */
    eStatus = i2c_wait();

    if( eStatus == IMU_OK )
    {
        I2C_SendByte( ( IMU_I2C_ADDR << 1 ) | I2C_WRITE );      /* 0x68+W */
        eStatus = i2c_wait();
    }

    if( eStatus == IMU_OK )
    {
        I2C_SendByte( ucReg );                                  /* which register */
        eStatus = i2c_wait();
    }

    if( eStatus == IMU_OK )
    {
        I2C_Start();                                            /* Sr */
        eStatus = i2c_wait();
    }

    if( eStatus == IMU_OK )
    {
        I2C_SendByte( ( IMU_I2C_ADDR << 1 ) | I2C_READ );       /* 0x68+R */
        eStatus = i2c_wait();
    }

    if( eStatus == IMU_OK )
    {
        I2C_RequestByte( false );                               /* data, then our NACK: "last byte" */
        eStatus = i2c_wait();
        *pucValue = I2C_GetByte();
    }

    I2C_Stop();                                                 /* P, even after an error */
    ( void ) i2c_wait();
    return eStatus;
}

/* YOUR TURN: read xLen registers, starting at ucReg, into pucData.
 *
 * The chip moves to the next register by itself after each byte, so you send
 * the register number only once. The start is the same as imu_read_reg().
 * Only the data part changes: which bytes do you ACK, and which one do you NACK? */
/*////////////////////////////////////////////////////////////////////////////*/
/*////////////////////////////////////////////////////////////////////////////*/
static ImuStatus_t imu_read_regs( uint8_t ucReg, uint8_t * pucData, size_t xLen )
{
    // ( void ) ucReg;
    // ( void ) pucData;
    // ( void ) xLen;
    // return IMU_ERR_TODO;
    ImuStatus_t eStatus;

    I2C_Start();                                                /* S */
    eStatus = i2c_wait();

    if( eStatus == IMU_OK )
    {
        I2C_SendByte( ( IMU_I2C_ADDR << 1 ) | I2C_WRITE );      /* 0x68+W */
        eStatus = i2c_wait();
    }

    if( eStatus == IMU_OK )
    {
        I2C_SendByte( ucReg );                                  /* which register */
        eStatus = i2c_wait();
    }

    if( eStatus == IMU_OK )
    {
        I2C_Start();                                            /* Sr */
        eStatus = i2c_wait();
    }

    if( eStatus == IMU_OK )
    {
        I2C_SendByte( ( IMU_I2C_ADDR << 1 ) | I2C_READ );       /* 0x68+R */
        eStatus = i2c_wait();
    }

    // if( eStatus == IMU_OK )
    // {
    //     I2C_RequestByte( false );                               /* data, then our NACK: "last byte" */
    //     eStatus = i2c_wait();
    //     // *pucValue = I2C_GetByte();
    //     pucData[ 0 ] = I2C_GetByte();
    // }
    if( eStatus == IMU_OK )
    {
        int ii;
        // int limit = 6;
        bool entry_to_I2C_RequestByte = true;
        for( ii = 0; ii < xLen; ii++ ) {
            if( ii == xLen - 1 )
                entry_to_I2C_RequestByte = false;
            I2C_RequestByte( entry_to_I2C_RequestByte );                               /* data, then our NACK: "last byte" */
            eStatus = i2c_wait();
            // *pucValue = I2C_GetByte();
            pucData[ ii ] = I2C_GetByte();
        }
    }

    I2C_Stop();                                                 /* P, even after an error */
    ( void ) i2c_wait();
    return eStatus;
}

/*////////////////////////////////////////////////////////////////////////////*/
/*////////////////////////////////////////////////////////////////////////////*/
static const char * prvName( ImuStatus_t eStatus )
{
    switch( eStatus )
    {
        case IMU_OK:          return "OK";
        case IMU_ERR_NACK:    return "NACK";
        case IMU_ERR_TIMEOUT: return "TIMEOUT";
        default:              return "TODO";
    }
    return;
}

/*////////////////////////////////////////////////////////////////////////////*/
/*////////////////////////////////////////////////////////////////////////////*/
static void prvStep1Task( void * pvParameters )
{
    uint8_t ucId = 0;
    uint8_t ucRaw[ 6 ] = { 0 };
    ImuStatus_t eStatus;
    uint32_t ulStart, ulTook;

    ( void ) pvParameters;

    printf( "\r\n1) Read WHO_AM_I (register 0x75)\r\n" );
    SIM_TraceClear();
    ulStart = SIM_Micros();
    eStatus = imu_read_reg( IMU_REG_WHO_AM_I, &ucId );
    ulTook = SIM_ElapsedUs( ulStart );
    printf( "   status=%s value=0x%02x time=%u us\r\n", prvName( eStatus ), ucId, ( unsigned ) ulTook );
    SIM_TracePrint();

    printf( "\r\n2) Same read with the IMU unplugged\r\n" );
    SIM_SetFault( SIM_FAULT_UNPLUGGED );
    SIM_TraceClear();
    ulStart = SIM_Micros();
    eStatus = imu_read_reg( IMU_REG_WHO_AM_I, &ucId );
    ulTook = SIM_ElapsedUs( ulStart );
    printf( "   status=%s time=%u us\r\n", prvName( eStatus ), ( unsigned ) ulTook );
    SIM_TracePrint();
    SIM_SetFault( SIM_FAULT_NONE );

    printf( "\r\n3) YOUR TURN: read 6 accelerometer bytes from 0x3B\r\n" );
    SIM_TraceClear();
    eStatus = imu_read_regs( IMU_REG_ACCEL_X_H, ucRaw, sizeof( ucRaw ) );
    printf( "   status=%s\r\n", prvName( eStatus ) );
    SIM_TracePrint();

    vTaskDelete( NULL );
    return;
}

/*////////////////////////////////////////////////////////////////////////////*/
/*////////////////////////////////////////////////////////////////////////////*/
void main_blinky( void )
{
    SIM_Init();
    xTaskCreate( prvStep1Task, "STEP1", configMINIMAL_STACK_SIZE * 4, NULL, tskIDLE_PRIORITY + 2, NULL );
    vTaskStartScheduler();

    for( ; ; )
    {
    }
    return;
}
