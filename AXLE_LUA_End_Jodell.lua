Rcmd1,Rcmd2,Rcmd3,Rcmd4 = GetGripCmd()
JD = 0x09
T1 = {JD,0x06,0x03,0xE8,0x00,0x00,0x00,0x00}
T2 = {JD,0x04,0x07,0xD0,0x00,0x01,0x00,0x00}
T3 = {JD,0x04,0x07,0xD1,0x00,0x01,0x00,0x00}
if(Rcmd1 == 1) then
    DelayMs(3)
    if(Rcmd3 == 0x02) then
    T1[5] = 0x00
    T1[6] = 0x00
    T1[7],T1[8] = CrcValue(T1[1],T1[2],T1[3],T1[4],T1[5],T1[6])
    EndTxGripData(T1[1],T1[2],T1[3],T1[4],T1[5],T1[6],T1[7],T1[8])
    DelayMs(30)
    Rxd1,Rxd2,Rxd3,Rxd4,Rxd5 = EndRxGripData()
    T1[5] = 0x00
    T1[6] = 0x01
    T1[7],T1[8] = CrcValue(T1[1],T1[2],T1[3],T1[4],T1[5],T1[6])
    EndTxGripData(T1[1],T1[2],T1[3],T1[4],T1[5],T1[6],T1[7],T1[8])
    DelayMs(30)
    Rxd1,Rxd2,Rxd3,Rxd4,Rxd5 = EndRxGripData()
    if(Rxd3 == nil) then
    GripStateBack(0)
    else
    GripStateBack(Rxd3)
    end
    end
    if(Rcmd3 == 0x03) then
    if(Rcmd4 == nil) then
    Rcmd4 = 0
    end
    if(Rcmd4 >= 50) then
    T1[5] = 0x03
    T1[6] = 0x0B
    else
    T1[5] = 0x04
    T1[6] = 0x0B
    end
    T1[7],T1[8] = CrcValue(T1[1],T1[2],T1[3],T1[4],T1[5],T1[6])
    EndTxGripData(T1[1],T1[2],T1[3],T1[4],T1[5],T1[6],T1[7],T1[8])
    DelayMs(10)
    Rxd1,Rxd2,Rxd3,Rxd4,Rxd5 = EndRxGripData()
    if(Rxd3 == nil) then
    GripStateBack(0)
    else
    GripStateBack(Rxd3)
    end
    end
    if(Rcmd3 == 0x04) then
    if(Rcmd4 == nil) then
    GripStateBack(0)
    else
    GripStateBack(Rcmd4)
    end
    end
    if(Rcmd3 == 0x05) then
    if(Rcmd4 == nil) then
    GripStateBack(0)
    else
    GripStateBack(Rcmd4)
    end
    end
    if(Rcmd3 == 0x08) then
    T2[7],T2[8] = CrcValue(T2[1],T2[2],T2[3],T2[4],T2[5],T2[6])
    EndTxGripData(T2[1],T2[2],T2[3],T2[4],T2[5],T2[6],T2[7],T2[8])
    DelayMs(10)
    a,Rxd1,Rxd2,Rxd3,Rxd4,Rxd5 = EndRxGripData()
    if((Rxd1 ~= nil) and (Rxd5 ~= nil) and (Rxd1 == JD) and (Rxd2 == 0x04)) then
        S = Rxd5 % 64
        if(S >= 48) then
        GripStateBack(1)
        else
        GripStateBack(0)
        end
    else
        GripStateBack(0)
    end
    end
    if(Rcmd3 == 0x07) then
    T2[7],T2[8] = CrcValue(T2[1],T2[2],T2[3],T2[4],T2[5],T2[6])
    EndTxGripData(T2[1],T2[2],T2[3],T2[4],T2[5],T2[6],T2[7],T2[8])
    DelayMs(10)
    a,Rxd1,Rxd2,Rxd3,Rxd4,Rxd5 = EndRxGripData()
    if((Rxd1 ~= nil) and (Rxd5 ~= nil) and (Rxd1 == JD) and (Rxd2 == 0x04)) then
        GripStateBack(Rxd5)
    else
        GripStateBack(0)
    end
    end
    if(Rcmd3 == 0x0a) then
    T3[7],T3[8] = CrcValue(T3[1],T3[2],T3[3],T3[4],T3[5],T3[6])
    EndTxGripData(T3[1],T3[2],T3[3],T3[4],T3[5],T3[6],T3[7],T3[8])
    DelayMs(10)
    a,Rxd1,Rxd2,Rxd3,Rxd4,Rxd5 = EndRxGripData()
    if((Rxd1 ~= nil) and (Rxd4 ~= nil) and (Rxd1 == JD) and (Rxd2 == 0x04)) then
        GripStateBack(Rxd4)
    else
        GripStateBack(0)
    end
    end
end
