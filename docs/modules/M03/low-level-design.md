# M03 low-level design

The application owns immutable settings sections. One loader maps trusted flat environment keys into sections before validation. Precedence is explicit overrides, process environment, selected dotenv, then defaults. Testing isolates ambient sources. The API can take a constructed settings snapshot.
