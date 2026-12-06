def accept_vehicle(vin, mileage):
    return {"vin": vin, "mileage": mileage}

# An intentional reverse dependency, violating the architecture contract.
from example.reception import intake
