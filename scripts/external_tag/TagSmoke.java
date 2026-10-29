import core.AbstractParameters;
import core.AbstractPlayer;
import core.Game;
import games.GameType;
import games.puertorico.PuertoRicoGameState;
import games.puertorico.PuertoRicoParameters;
import players.PlayerFactory;
import players.simple.RandomPlayer;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Random;

/** Standalone TAG smoke only. Does not certify rules or information equivalence. */
public class TagSmoke {
    /** Keep the requested four-player money correction in search copies too. */
    public static class ThreeCoinParameters extends PuertoRicoParameters {
        public ThreeCoinParameters() { startingDoubloons[4] = new int[]{3, 3, 3, 3, 0}; }
        @Override protected AbstractParameters _copy() { return new ThreeCoinParameters(); }
    }

    public static void main(String[] args) throws Exception {
        ThreeCoinParameters params = new ThreeCoinParameters();
        Game game = GameType.PuertoRico.createGameInstance(4, 20261030L, params);
        List<AbstractPlayer> agents = new ArrayList<>();
        if (args.length > 1) agents.add(PlayerFactory.createPlayer(args[1]));
        while (agents.size() < 4) agents.add(new RandomPlayer(new Random(20261030L + agents.size())));
        game.reset(agents, 20261030L);
        PuertoRicoGameState state = (PuertoRicoGameState) game.getGameState();
        int[] money = new int[4];
        for (int i = 0; i < 4; i++) {
            money[i] = state.getDoubloons(i);
            if (money[i] != 3) throw new AssertionError("Initial money not three");
        }
        PuertoRicoParameters copied = (PuertoRicoParameters) state.copy(0).getGameParameters();
        if (copied.startingDoubloons[4][0] != 3) throw new AssertionError("Copy lost money patch");
        long start = System.nanoTime();
        int steps = 0;
        while (state.isNotTerminal()) {
            if (++steps > 10000 || (System.nanoTime() - start) / 1e9 > 120)
                throw new IllegalStateException("Smoke exceeded bounded game budget");
            game.oneAction();
        }
        double[] scores = new double[4];
        for (int i = 0; i < 4; i++) scores[i] = state.getGameScore(i);
        String json = "{\"status\":\"PASS\",\"scope\":\"upstream_engine_smoke_only\","
            + "\"players\":4,\"initial_money\":" + Arrays.toString(money)
            + ",\"copy_preserves_three_coins\":true,\"steps\":" + steps
            + ",\"elapsed_seconds\":" + (System.nanoTime() - start) / 1e9
            + ",\"scores\":" + Arrays.toString(scores)
            + ",\"mcts_seats\":" + (args.length > 1 ? 1 : 0)
            + ",\"training_pool_admitted\":false}";
        Files.writeString(Path.of(args[0]), json);
        System.out.println(json);
    }
}
