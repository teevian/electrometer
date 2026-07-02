-- Keithley 2636B TSP - pulso simples de corrente em smua

local pulse_current = 10e-3    -- A, corrente durante o pulso
local idle_current = 0         -- A, corrente entre pulsos
local voltage_limit = 5        -- V, compliance de tensao
local pulse_time = 0.5         -- s, tempo ligado
local idle_time = 0.5          -- s, tempo desligado
local pulse_count = 10         -- numero de pulsos; usar nil para repetir sem fim

reset()

smua.source.func = smua.OUTPUT_DCAMPS
smua.source.limitv = voltage_limit
smua.source.leveli = idle_current
smua.source.output = smua.OUTPUT_ON

local n = 0

while pulse_count == nil or n < pulse_count do
    smua.source.leveli = pulse_current
    delay(pulse_time)

    smua.source.leveli = idle_current
    delay(idle_time)

    n = n + 1
end

smua.source.leveli = idle_current
smua.source.output = smua.OUTPUT_OFF
