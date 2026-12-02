# I2c

## Engineering practice
Budget total bus capacitance and pullup. For RC rise time measured 30–70%, tr≈0.8473RC; upper R from rise-time limit, lower R from sink current and VOL. Check level translators and power-off domains.

## Inspection and acceptance
Calculate feasible pullup interval for actual speed mode; inspect stubs and verify waveform at endpoints. Inspect actual pin, net, layer and route geometry with targeted scene/native queries as applicable; distinguish measured geometry from modeled electrical behavior.

## Limits
Multiple parallel pullups change effective resistance; use exact I2C mode limits. Source numerical constraints from the exact component/interface and actual stackup; record assumptions, tolerance and test method.

## References
- [TI SPRAAR7J high-speed interface layout](https://www.ti.com/lit/an/spraar7j/spraar7j.pdf)
- [TI I2C pull-up calculation](https://www.ti.com/lit/an/slva689a/slva689a.pdf)
