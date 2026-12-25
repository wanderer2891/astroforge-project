/* Simulated I2C peripheral, with the IMU as the only chip on the bus. */
#include "sim_internal.h"

#define BIT_TICKS     63u                   /* 2.5 us per bit = 400 kHz */
#define BYTE_TICKS    ( 9u * BIT_TICKS )    /* 8 data bits + ACK/NACK */

typedef enum { BUS_IDLE, BUS_WAIT_ADDR, BUS_WAIT_REG, BUS_WRITING, BUS_READING, BUS_IGNORED } BusState_t;

static BusState_t eBus = BUS_IDLE;
static uint8_t ucReg = 0;                   /* the chip's register pointer */
static uint8_t ucRx = 0xFF;
static bool bNack = false;
static bool bStuck = false;
static uint32_t ulClockPulses = 0;
static uint32_t ulStartTicks = 0;
static uint32_t ulNeedTicks = 0;

static void prvBusyFor( uint32_t ulTicks )
{
    ulStartTicks = SIM_Ticks();
    ulNeedTicks = ulTicks;
}

uint32_t I2C_Status( void )
{
    uint32_t ulStatus = 0;

    if( bStuck || ( ( SIM_Ticks() - ulStartTicks ) < ulNeedTicks ) )
    {
        ulStatus |= I2C_BUSY;
    }
    else if( bNack )
    {
        ulStatus |= I2C_NACK;               /* only valid once the byte is over */
    }

    return ulStatus;
}

void I2C_Start( void )
{
    bNack = false;

    if( eSimFault == SIM_FAULT_SDA_STUCK )
    {
        /* START needs SDA to fall, but the chip already holds it low. */
        bStuck = true;
        SIM_Trace( SIM_TRACE_STUCK, 0, 0 );
        return;
    }

    SIM_Trace( ( eBus == BUS_IDLE ) ? SIM_TRACE_START : SIM_TRACE_RESTART, 0, 0 );
    eBus = BUS_WAIT_ADDR;
    prvBusyFor( BIT_TICKS );
}

void I2C_SendByte( uint8_t ucByte )
{
    bool bAck = false;

    if( bStuck )
    {
        return;
    }

    SIM_Trace( ( eBus == BUS_WAIT_ADDR ) ? SIM_TRACE_ADDR : SIM_TRACE_TX, ucByte, 0 );

    switch( eBus )
    {
        case BUS_WAIT_ADDR:
            bAck = ( ( ucByte >> 1 ) == IMU_I2C_ADDR ) && ( eSimFault != SIM_FAULT_UNPLUGGED );
            eBus = !bAck ? BUS_IGNORED : ( ( ucByte & I2C_READ ) ? BUS_READING : BUS_WAIT_REG );
            break;

        case BUS_WAIT_REG:
            ucReg = ucByte;
            eBus = BUS_WRITING;
            bAck = true;
            break;

        case BUS_WRITING:
            IMU_WriteReg( ucReg++, ucByte );
            bAck = true;
            break;

        default:                            /* nobody is listening */
            break;
    }

    bNack = !bAck;
    SIM_Trace( bAck ? SIM_TRACE_ACK : SIM_TRACE_NACK, 0, 0 );
    prvBusyFor( BYTE_TICKS );
}

void I2C_RequestByte( bool bAck )
{
    if( bStuck )
    {
        return;
    }

    /* If no chip is driving SDA, the pull-up makes every bit a 1. */
    ucRx = ( eBus == BUS_READING ) ? IMU_ReadReg( ucReg++ ) : 0xFF;
    bNack = false;

    SIM_Trace( SIM_TRACE_RX, ucRx, 0 );
    SIM_Trace( bAck ? SIM_TRACE_ACK : SIM_TRACE_NACK, 0, 0 );

    if( !bAck )
    {
        eBus = BUS_IGNORED;                 /* our NACK tells the chip to let go of SDA */
    }

    prvBusyFor( BYTE_TICKS );
}

uint8_t I2C_GetByte( void )
{
    return ucRx;
}

void I2C_Stop( void )
{
    if( bStuck )
    {
        return;
    }

    SIM_Trace( SIM_TRACE_STOP, 0, 0 );
    eBus = BUS_IDLE;
    bNack = false;
    prvBusyFor( BIT_TICKS );
}

void I2C_PulseClock( void )
{
    SIM_Trace( SIM_TRACE_CLOCK, 0, 0 );

    /* After 9 pulses the chip has shifted out its byte and releases SDA. */
    if( bStuck && ( ++ulClockPulses >= 9u ) )
    {
        bStuck = false;
        ulClockPulses = 0;
        eBus = BUS_IDLE;
        SIM_SetFault( SIM_FAULT_NONE );
    }

    prvBusyFor( BIT_TICKS );
}
