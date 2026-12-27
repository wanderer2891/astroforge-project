/* Step 1: talk to the IMU over I2C.
 *
 * imu_read_reg() is finished and works. It reads ONE register.
 * Your job is imu_read_regs(), further down, which reads SEVERAL in a row. */
#include <stdio.h>
#include "FreeRTOS.h"
#include "task.h"
#include "sim_bus.h"
#include "semphr.h"


/* We assume SPI is 100x faster than I2C */
#define I2C_TIMEOUT_US    1000
#define SPI_TIMEOUT_US    10

/*////////////////////////////////////////////////////////////////////////////*/
/*////////////////////////////////////////////////////////////////////////////*/
static SemaphoreHandle_t xSpiDone;

/*////////////////////////////////////////////////////////////////////////////*/
/*////////////////////////////////////////////////////////////////////////////*/
typedef enum
{
    IMU_OK,
    IMU_ERR_NACK,       /* nobody answered: dead or unplugged */
    IMU_ERR_TIMEOUT,    /* the bus never finished: stuck */
    IMU_ERR_ASLEEP,     /* The IMU is asleep */
    IMU_ERR_TODO        /* not written yet */
} ImuStatus_t;

/*////////////////////////////////////////////////////////////////////////////*/
/*////////////////////////////////////////////////////////////////////////////*/
static const char * prvName( ImuStatus_t eStatus );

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

/*////////////////////////////////////////////////////////////////////////////*/
/*////////////////////////////////////////////////////////////////////////////*/
static ImuStatus_t ImuStatus_spi_wait( void )
{
    uint32_t ulStart = SIM_Micros();
    while( SPI_Status() & SPI_BUSY ) {
        if( SIM_ElapsedUs( ulStart) > SPI_TIMEOUT_US )
            return IMU_ERR_TIMEOUT;
    }
    return ( SPI_Status() & SPI_BUSY ) ? IMU_ERR_NACK : IMU_OK;
}

/*////////////////////////////////////////////////////////////////////////////*/
/*////////////////////////////////////////////////////////////////////////////*/
static uint8_t imu_spi_read_reg( uint8_t ucReg )
{
    ImuStatus_t eStatus;

    /* 1. CS low */
    SPI_Select();

    /* 2. send byte 1, then wait while SPI_Status() says SPI_BUSY */
    SPI_SendByte( ucReg | IMU_SPI_READ );
    eStatus = ImuStatus_spi_wait(  );
    if( eStatus != IMU_OK ) {
        return 0;
    }

    /* 3. send byte 2, then wait again */
    SPI_SendByte( 0xFF );
    eStatus = ImuStatus_spi_wait(  );
    if( eStatus != IMU_OK ) {
        return 0;
    }

    /* 4. take the received byte into ucValue */
    uint8_t received = SPI_GetByte();

    /* 5. CS high */
    SPI_Deselect();

    return received;
}

/*////////////////////////////////////////////////////////////////////////////*/
/*////////////////////////////////////////////////////////////////////////////*/
static ImuStatus_t imu_spi_write_reg( uint8_t ucReg, uint8_t ucValue )
{
    ImuStatus_t eStatus;
    /* 1. CS low */
    SPI_Select();

    /* 2. send byte 1, then wait while SPI_Status() says SPI_BUSY */
    SPI_SendByte( ucReg );
    eStatus = ImuStatus_spi_wait(  );
    if( eStatus != IMU_OK ) {
        return eStatus;
    }
    /* 3. We received meaningless byte on MISO line */
    SPI_GetByte();
    SPI_SendByte( ucValue );
    if( eStatus != IMU_OK ) {
        return eStatus;
    }
    /* 4. We received meaningless byte on MISO line */
    SPI_GetByte();

    /* 5. CS high */
    SPI_Deselect();
    return eStatus;
}

/*////////////////////////////////////////////////////////////////////////////*/
/*////////////////////////////////////////////////////////////////////////////*/
static bool imu_spi_wake_up()
{
    ImuStatus_t eStatus;
    uint8_t wakeUpValue = 0x00u;
    eStatus = imu_spi_write_reg( IMU_REG_PWR_MGMT_1, wakeUpValue );
    if( IMU_ERR_ASLEEP == eStatus )
        return 0;
    uint8_t statusValue = imu_spi_read_reg( IMU_REG_PWR_MGMT_1 | IMU_SPI_READ );
    if( statusValue == 0x40 )
        return false;
    return true;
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
        size_t ii;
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

/* You already have every piece you need in imu_read_reg(): copy its body,
   remove what this call doesn't need, and send ucValue after ucReg.
*/
/* S | 0x68+W | A | 0x6b | A | 0x00 | A | P */
/*////////////////////////////////////////////////////////////////////////////*/
/*////////////////////////////////////////////////////////////////////////////*/
static ImuStatus_t imu_write_reg( uint8_t ucReg, uint8_t ucValue )
{
    ( void )ucValue;
    ImuStatus_t eStatus;
    // Attention, a call is starting
    I2C_Start();                                                /* S */
    eStatus = i2c_wait();

    // IMU, I want to write to you
    if( eStatus == IMU_OK )
    {
        I2C_SendByte( ( IMU_I2C_ADDR << 1 ) | I2C_WRITE );      /* 0x68+W */
        eStatus = i2c_wait(); // getting an ACk from the IMU
    }

    if( eStatus == IMU_OK )
    {
        I2C_SendByte( ucReg ); /* which register, here 0x6B */
        eStatus = i2c_wait(); // getting ACK from IMU
    }
    if( eStatus == IMU_OK )
    {
        uint8_t valueZero = 0x00u;
        I2C_SendByte( valueZero );
        eStatus = i2c_wait(); // getting ACK from IMU
    }
    // if( eStatus == IMU_OK )
    // {
    //     I2C_Start();                                            /* Sr */
    //     eStatus = i2c_wait();
    // }

    // if( eStatus == IMU_OK )
    // {
    //     I2C_SendByte( ( IMU_I2C_ADDR << 1 ) | I2C_READ );       /* 0x68+R */
    //     eStatus = i2c_wait();
    // }

    // if( eStatus == IMU_OK )
    // {
    //     I2C_RequestByte( false );                               /* data, then our NACK: "last byte" */
    //     eStatus = i2c_wait();
    //     *pucValue = I2C_GetByte();
    // }

    I2C_Stop();                                                 /* P, even after an error */
    ( void ) i2c_wait();
    return eStatus;
}

/*////////////////////////////////////////////////////////////////////////////*/
/*////////////////////////////////////////////////////////////////////////////*/
static ImuStatus_t imu_init( void )
{
    uint8_t ucId = 0;
    ImuStatus_t eStatus;


    uint8_t ucRaw[ 6 ] = { 0 };
    uint32_t        ulStart, ulTook;


    // step 1
    printf( "\r\nimu_init - 1) Read WHO_AM_I (register 0x75)\r\n" );
    SIM_TraceClear();
    ulStart = SIM_Micros();
    /* 1. read the WHO_AM_I register into ucId (same call as in part 1) */
    eStatus = imu_read_reg( IMU_REG_WHO_AM_I, &ucId );
    if( eStatus == IMU_OK ) {
        ulTook = SIM_ElapsedUs( ulStart );
        printf( "   status=%s value=0x%02x time=%u us\r\n", prvName( eStatus ), ucId, ( unsigned ) ulTook );
        SIM_TracePrint();
        

        ulStart = SIM_Micros();
        /* 2. only if eStatus is IMU_OK: wake the IMU (same call as in part 3),
            and keep its result in eStatus */
        imu_write_reg( IMU_REG_PWR_MGMT_1, 0 ); // IMU_REG_PWR_MGMT_1 is '0x6Bu'
        eStatus = imu_read_regs( IMU_REG_PWR_MGMT_1, &ucRaw[0], sizeof( uint8_t ) );
        if( ucRaw[0] == 0x40 ) {
            eStatus = IMU_ERR_ASLEEP;
        }
        return eStatus;

        // if( IMU_ERR_NACK == eStatus ) {
        //     int ii = 0;
        //     /* start counting how many ms before detecting IMU unplugged or dead. */
        //     int count_IMU_ERR_NACK = 1;
        //     for( ii = 0; ii < 3; ii++ ) {
        //         imu_write_reg( IMU_REG_PWR_MGMT_1, 0 ); // IMU_REG_PWR_MGMT_1 is '0x6Bu'
        //         eStatus = imu_read_regs( IMU_REG_ACCEL_X_H, ucRaw, sizeof( ucRaw ) );
        //         if( eStatus == IMU_ERR_NACK ) {
        //             count_IMU_ERR_NACK++;
        //         } else {
        //             return eStatus; /* We encountered IMU_ERR_NACK one time, but at least one of 3 other consecutive reads was good */
        //         }
        //     }
        //     ulTook = SIM_ElapsedUs( ulStart );
        //     if( 4 == count_IMU_ERR_NACK ) {
        //         printf( "   status=%s after 4 consecutive read requests. IMU needs rstarting\r\n", prvName( eStatus ) );
        //         return IMU_ERR_NACK;
        //     }
        // } else { /* Else, we never encountered IMU_ERR_NACK after reading IMU_REG_WHO_AM_I, so we return */
        //     return eStatus;
        // }
        // return eStatus;
    }
    // else {
    //     ulTook = SIM_ElapsedUs( ulStart );
    //     printf( "   status=%s Could not even read WHO_AM_I time=%u us\r\n", prvName( eStatus ), ( unsigned ) ulTook );
    //     return eStatus;
    // }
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
        case IMU_ERR_ASLEEP:  return "ASLEEP";
        default:              return "TODO";
    }
    return "TODO";
}

/*////////////////////////////////////////////////////////////////////////////*/
/*////////////////////////////////////////////////////////////////////////////*/
void reset_IMU( void )
{
    static const bool RESET_IMU_FAILS = true;
    if( false == RESET_IMU_FAILS ) {
        SIM_SetFault( SIM_FAULT_NONE );
        printf( "\treset_IMU - IMU is reset\r\n" );
    } else {
        printf( "\treset_IMU - FAILED IMU reset\r\n" );
    }
    return;
}

/*////////////////////////////////////////////////////////////////////////////*/
/*////////////////////////////////////////////////////////////////////////////*/
void SPI_DMA_IRQHandler( void )
{
    BaseType_t xWoken = pdFALSE;

    /* There's no "take" and no reading in it: it only rings the bell.*/
    // xSemaphoreTake( xSpiDone, portMAX_DELAY );
    // uint8_t spi_byte = imu_spi_read_reg( IMU_REG_WHO_AM_I );
    // if( spi_byte != 0x68u )
    //     return;
    
    /* 3. PIZZA - The delivery person rings	The ISR: xSemaphoreGiveFromISR() */
    xSemaphoreGiveFromISR( xSpiDone, &xWoken );
    portYIELD_FROM_ISR( xWoken );
}

/*////////////////////////////////////////////////////////////////////////////*/
/*////////////////////////////////////////////////////////////////////////////*/
static ImuStatus_t imu_spi_read_accel_dma( uint8_t * pucRx )
{
    /*
        The 7 bytes take about 6 us.
        The IMU is set to update every 10 ms, or 10,000 us.
        So in theory, imu_spi_read_accel_dma could be executed 10,000 / 6 = 1666 times
        We want one dma read to take up to 80% of 10,000 us. leaving 2,000 us
        (2 ms) of breating between dma access.
        So we impose imu_spi_read_accel_dma to execute within 8,000 us, or 8 ms.

    */
    int timeOutMs = 8;
    ImuStatus_t eStatus;
    static uint8_t ucTx[ 7 ] = { 0 };

    /* 1. put the question in ucTx[ 0 ]: read, starting at IMU_REG_ACCEL_X_H */
    ucTx[ 0 ] = IMU_REG_ACCEL_X_H | IMU_SPI_READ;

    /* 2. CS low */
    SPI_Select(  );

    /* 3. start the DMA: 7 bytes, ucTx goes out, pucRx is filled */
    SPI_StartDma( (uint8_t*)ucTx, pucRx, 7 ); /* 1. PIZZA - You order	SPI_StartDma()*/
    int pDres = xSemaphoreTake( xSpiDone, pdMS_TO_TICKS( timeOutMs ) ); /* 2. PIZZA - You sleep until the doorbell rings	xSemaphoreTake( xSpiDone, ... ) */
    if( pDres == pdTRUE )
        eStatus = IMU_OK;
    else
        eStatus = IMU_ERR_TIMEOUT;


    /* 5. CS high */
    SPI_Deselect(  );
    return eStatus;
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


    // step 1
    printf( "\r\nprvStep1Task - 1) Read WHO_AM_I (register 0x75)\r\n" );
    SIM_TraceClear();
    ulStart = SIM_Micros();
    eStatus = imu_read_reg( IMU_REG_WHO_AM_I, &ucId );
    ulTook = SIM_ElapsedUs( ulStart );
    printf( "   status=%s value=0x%02x time=%u us\r\n", prvName( eStatus ), ucId, ( unsigned ) ulTook );
    SIM_TracePrint();

    // step 2
    printf( "\r\nprvStep1Task - 2) Same read with the IMU unplugged\r\n" );
    SIM_SetFault( SIM_FAULT_UNPLUGGED ); // I'm guessing this makes believe the IMU is unplugged
    SIM_TraceClear(); // I don't know what this is supposed to do
    ulStart = SIM_Micros(); // this returns us after app started
    // In step 2, we were not reading any register - changed below
    // eStatus = imu_read_reg( IMU_REG_WHO_AM_I, &ucId );
    eStatus = imu_init();
    ulTook = SIM_ElapsedUs( ulStart ); // where are we now, in time, after sim started
    if( IMU_OK != ulTook ) {
        printf( "IMU needs reboot\n" );
    }
    printf( "   status=%s time=%u us\r\n", prvName( eStatus ), ( unsigned ) ulTook );
    SIM_TracePrint(); // this seems to return transaction to IMU
    SIM_SetFault( SIM_FAULT_NONE ); // Then set no fault

    printf( "\r\nprvStep1Task - 3) YOUR TURN: read 6 accelerometer bytes from 0x3B\r\n" );
    SIM_TraceClear();
    // imu_write_reg( IMU_REG_PWR_MGMT_1, 0 ); // IMU_REG_PWR_MGMT_1 is '0x6Bu'
    // eStatus = imu_read_regs( IMU_REG_ACCEL_X_H, ucRaw, sizeof( ucRaw ) );
    eStatus = imu_init();
    if( eStatus == IMU_OK )
        eStatus = imu_read_regs( IMU_REG_ACCEL_X_H, ucRaw, sizeof( ucRaw ) );
    
    printf( "   prvStep1Task - 3.1) status=%s\r\n", prvName( eStatus ) );
    SIM_TracePrint();

    TickType_t xWake = xTaskGetTickCount();
    static const int IMU_CYCLE_MS = 10;
    static const int NUM_IMU_INIT_BEFORE_GIVE_UP = 2;
    static const int NUM_BAD_SAMPLES_TO_TRIGGER_IMU_INIT = 4;
    int ii = 0;
    int count_bad = 0;
    int reset_failed = 0;
    /*
        i = 0
        i = 1
        i = 2
        i = 3   count_bad = 1
        i = 4   count_bad = 2
        i = 5   count_bad = 3
        i = 6   count_bad = 4 - 1st reset - limit_sample_count set to 'ii + NUM_BAD_SAMPLES_TO_TRIGGER_IMU_INIT + 1', otherwise, 2nd reset attempt not possible.
        i = 7   count_bad = 1
        i = 8   count_bad = 2
        i = 9   count_bad = 3
        i = 10  count_bad = 4 - 1st reset
    */
    int limit_sample_count = 10;
    for( ii = 0; ii < limit_sample_count; ii++ ) {
        if( ii == 3 )
            SIM_SetFault( SIM_FAULT_UNPLUGGED );
        eStatus = imu_read_regs( IMU_REG_ACCEL_X_H, ucRaw, sizeof( ucRaw ) );
        if( eStatus != IMU_OK ) {
            count_bad = count_bad + 1;

            if( count_bad > 3 )
            {
                reset_IMU();
                count_bad = 0;
                reset_failed = reset_failed + 1;
                if( limit_sample_count < ii + NUM_BAD_SAMPLES_TO_TRIGGER_IMU_INIT + 1 )
                    limit_sample_count = ii + NUM_BAD_SAMPLES_TO_TRIGGER_IMU_INIT + 1;
                eStatus = imu_init();
                if( IMU_OK == eStatus )
                    reset_failed = 0;
                if( reset_failed == NUM_IMU_INIT_BEFORE_GIVE_UP ) {
                    printf( "\tgiving up - IMU cannot be recovered!\r\n" );
                    break;
                }
            }
        } else {
            count_bad = 0;
        }
        printf( "prvStep1Task - 3.2 - run %d/%d - status = %s\r\n", ii+1, limit_sample_count, prvName( eStatus ) );
        vTaskDelayUntil( &xWake, pdMS_TO_TICKS( IMU_CYCLE_MS ) );
    }


    vTaskDelete( NULL );
    return;
}

/*////////////////////////////////////////////////////////////////////////////*/
/*////////////////////////////////////////////////////////////////////////////*/
static void SpiTask( void * pvParameters )
{
    /* PART 1: once, at startup */
    TickType_t xWake = xTaskGetTickCount(  );
    ( void ) pvParameters;
    SIM_TraceClear();
    uint8_t spi_byte = imu_spi_read_reg( IMU_REG_WHO_AM_I );
    SIM_TracePrint();

    printf( "spi_byte = %02x\r\n", (unsigned int)spi_byte );

    SIM_TraceClear();
    // bool bAwake = imu_spi_wake_up();
    printf( "before = %02x\r\n", ( unsigned int ) imu_spi_read_reg( IMU_REG_PWR_MGMT_1 ) );
    bool bAwake = imu_spi_wake_up();
    printf( "after  = %02x\r\n", ( unsigned int ) imu_spi_read_reg( IMU_REG_PWR_MGMT_1 ) );
    SIM_TracePrint();

    static uint64_t counter = 0ul;
    static uint16_t divider = 100ul;
    ImuStatus_t eStatus;
    uint8_t ucDma[ 7 ] = { 0 };
    int i;
    for( ; ; )
    {
        /* PART 2: every 10 ms, forever */
        if( true == bAwake ) {
            // printf( "IMU is awake (from SPI)\r\n" );
            // ;
            /* PIZZA - 4. You open the door and eat	Your task uses ucDma */
            eStatus = imu_spi_read_accel_dma( ucDma );
            
            
            if( 0 == (counter % divider ) ) {
                if( IMU_OK == eStatus ) {
                    for( i = 1; i < 7; i++ )
                        printf( "ucDma[%d] = %02x\r\n", i, ( unsigned int ) ucDma[ i ] );
                    printf( "\r\n" );
                } else {
                    printf( "DMA timeout\r\n" );
                }
            }
            
        } else {
            printf( "IMU is sleeping (from SPI)\r\n" );
        }
        counter = counter + 1;
        vTaskDelayUntil( &xWake, pdMS_TO_TICKS( 10 ) );
    }


    vTaskDelete( NULL );
}

/*////////////////////////////////////////////////////////////////////////////*/
/*////////////////////////////////////////////////////////////////////////////*/
void main_blinky( void )
{
    SIM_Init();




    xTaskCreate( SpiTask, "SPI_READ_IMU", configMINIMAL_STACK_SIZE * 4, NULL, tskIDLE_PRIORITY + 2, NULL );
    xSpiDone = xSemaphoreCreateBinary();
    configASSERT( xSpiDone != NULL );
    vTaskStartScheduler();

    for( ; ; )
    {
    }
    return;
}
