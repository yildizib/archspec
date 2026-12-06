package example.reception;

import example.workshop.Service;

public class Intake {
    public String accept(String vin) {
        return new Service().accept(vin);
    }
}
