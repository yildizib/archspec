CREATE TABLE public.car (
    vin varchar(20) PRIMARY KEY,
    plate text,
    registered_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE public.visit (
    id uuid PRIMARY KEY,
    vin varchar(20) NOT NULL REFERENCES public.car(vin),
    mileage integer NOT NULL CHECK (mileage >= 0)
);
